"""Endpoint loading, JSON-RPC transport, metrics, and sqlite sample storage."""

from __future__ import annotations

import json
import sqlite3
import statistics
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

BLOCK_METHOD = 'eth_blockNumber'

SCHEMA = '''
CREATE TABLE IF NOT EXISTS samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    endpoint TEXT NOT NULL,
    ok INTEGER NOT NULL,
    latency_ms REAL NOT NULL,
    block INTEGER,
    error TEXT,
    captured_at TEXT NOT NULL DEFAULT (datetime('now'))
)
'''


@dataclass
class ProbeResult:
    endpoint: str
    ok: bool
    latency_ms: float
    block: Optional[int] = None
    error: Optional[str] = None


def load_endpoints(path):
    '''Read one URL per line, dropping blanks, comments, and duplicates.'''
    endpoints = []
    for raw in Path(path).read_text(encoding='utf-8').splitlines():
        line = raw.split('#', 1)[0].strip()
        if line and line not in endpoints:
            endpoints.append(line)
    return endpoints


def build_payload(method=BLOCK_METHOD, params=None, request_id=1):
    body = {
        'jsonrpc': '2.0',
        'id': request_id,
        'method': method,
        'params': params or [],
    }
    return json.dumps(body).encode('utf-8')


def post_json(url, payload, timeout):
    request = urllib.request.Request(
        url, data=payload, headers={'Content-Type': 'application/json'}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def decode_block_number(body):
    document = json.loads(body.decode('utf-8'))
    if 'error' in document:
        raise ValueError(str(document['error'].get('message', 'rpc error')))
    result = document.get('result')
    if not isinstance(result, str):
        raise ValueError('missing hex result')
    return int(result, 16)


def probe(endpoint, timeout=5.0, method=BLOCK_METHOD, transport=post_json):
    '''Time a single JSON-RPC call, capturing failures instead of raising.'''
    payload = build_payload(method)
    started = time.perf_counter()
    try:
        block = decode_block_number(transport(endpoint, payload, timeout))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        elapsed = (time.perf_counter() - started) * 1000.0
        message = str(exc) or exc.__class__.__name__
        return ProbeResult(endpoint, False, elapsed, None, message)
    elapsed = (time.perf_counter() - started) * 1000.0
    return ProbeResult(endpoint, True, elapsed, block, None)


def percentile(values, fraction):
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = int(round(fraction * (len(ordered) - 1)))
    return ordered[min(index, len(ordered) - 1)]


def summarize(results):
    latencies = [r.latency_ms for r in results]
    failures = sum(1 for r in results if not r.ok)
    blocks = [r.block for r in results if r.ok and r.block is not None]
    return {
        'samples': len(results),
        'ok': len(results) - failures,
        'failed': failures,
        'median_ms': round(statistics.median(latencies), 2) if latencies else 0.0,
        'p95_ms': round(percentile(latencies, 0.95), 2),
        'max_ms': round(max(latencies), 2) if latencies else 0.0,
        'head': max(blocks) if blocks else None,
    }


def freshness(results):
    '''Blocks behind the freshest head seen in the run, per endpoint.'''
    reachable = [r for r in results if r.ok and r.block is not None]
    if not reachable:
        return {}
    head = max(r.block for r in reachable)
    return {r.endpoint: head - r.block for r in reachable}


def connect(path=None):
    if path is not None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path) if path else ':memory:')
    connection.execute(SCHEMA)
    connection.commit()
    return connection


def record(connection, results):
    rows = [(r.endpoint, int(r.ok), r.latency_ms, r.block, r.error) for r in results]
    connection.executemany(
        'INSERT INTO samples (endpoint, ok, latency_ms, block, error)'
        ' VALUES (?, ?, ?, ?, ?)',
        rows,
    )
    connection.commit()
    return len(rows)


def recent_medians(connection, limit=50):
    cursor = connection.execute(
        'SELECT endpoint, latency_ms FROM samples WHERE ok = 1 ORDER BY id DESC LIMIT ?',
        (limit,),
    )
    buckets = {}
    for endpoint, latency in cursor.fetchall():
        buckets.setdefault(endpoint, []).append(latency)
    return {name: round(statistics.median(values), 2) for name, values in buckets.items()}
