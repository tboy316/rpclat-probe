"""rpclat command line: latency and block freshness across RPC endpoints."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .probe import (
    connect,
    freshness,
    load_endpoints,
    probe,
    recent_medians,
    record,
    summarize,
)


def build_parser():
    parser = argparse.ArgumentParser(
        prog='rpclat',
        description='Measure JSON-RPC latency and block freshness across endpoints.',
    )
    parser.add_argument('endpoints', type=Path, help='file with one RPC URL per line')
    parser.add_argument('--samples', type=int, default=3, help='probes per endpoint')
    parser.add_argument('--timeout', type=float, default=5.0, help='request timeout in seconds')
    parser.add_argument('--method', default='eth_blockNumber', help='JSON-RPC method to call')
    parser.add_argument('--db', type=Path, help='sqlite file for sample history')
    parser.add_argument('--json', action='store_true', help='print a JSON report')
    return parser


def run(args):
    try:
        endpoints = load_endpoints(args.endpoints)
    except OSError as exc:
        print(f'cannot read endpoint file: {exc}', file=sys.stderr)
        return 2
    if not endpoints:
        print('no endpoints found', file=sys.stderr)
        return 2
    if args.samples < 1:
        print('--samples must be at least 1', file=sys.stderr)
        return 2
    results = []
    for endpoint in endpoints:
        for _ in range(args.samples):
            results.append(probe(endpoint, timeout=args.timeout, method=args.method))
    summary = summarize(results)
    lag = freshness(results)
    if args.db is not None:
        connection = connect(args.db)
        record(connection, results)
        history = recent_medians(connection)
        connection.close()
    else:
        history = {}
    report = {
        'summary': summary,
        'lag': lag,
        'history': history,
        'results': [result.__dict__ for result in results],
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_table(results, lag)
        print(
            f"{summary['ok']}/{summary['samples']} ok  "
            f"median {summary['median_ms']:.1f}ms  "
            f"p95 {summary['p95_ms']:.1f}ms  max {summary['max_ms']:.1f}ms"
        )
    return 0 if summary['failed'] == 0 else 1


def print_table(results, lag):
    print(f"{'endpoint':<34} {'ok':<3} {'ms':>8} {'block':>10} {'lag':>5}")
    for result in results:
        block = '-' if result.block is None else str(result.block)
        behind = lag.get(result.endpoint)
        status = 'yes' if result.ok else 'no'
        lag_text = '-' if behind is None else behind
        print(
            f'{result.endpoint:<34} {status:<3}'
            f' {result.latency_ms:8.1f} {block:>10} {lag_text:>5}'
        )


def main(argv=None):
    return run(build_parser().parse_args(argv))


if __name__ == '__main__':
    raise SystemExit(main())
