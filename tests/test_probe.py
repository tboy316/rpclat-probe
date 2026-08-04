import json
import pathlib
import sqlite3
import tempfile
import unittest

from rpclat import probe as probe_module
from rpclat.probe import (
    ProbeResult,
    decode_block_number,
    freshness,
    load_endpoints,
    percentile,
    probe,
    recent_medians,
    record,
    summarize,
)


class EndpointFileTest(unittest.TestCase):
    def test_skips_comments_blanks_and_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'endpoints.txt'
            path.write_text(
                '# primary\nhttp://127.0.0.1:8545\n\nhttp://127.0.0.1:8546\nhttp://127.0.0.1:8545\n',
                encoding='utf-8',
            )
            self.assertEqual(
                load_endpoints(path),
                ['http://127.0.0.1:8545', 'http://127.0.0.1:8546'],
            )


class DecodeTest(unittest.TestCase):
    def test_hex_result(self):
        body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'result': '0x1f4'}).encode()
        self.assertEqual(decode_block_number(body), 500)

    def test_rpc_error_is_value_error(self):
        body = json.dumps(
            {'jsonrpc': '2.0', 'id': 1, 'error': {'message': 'rate limited'}}
        ).encode()
        with self.assertRaises(ValueError):
            decode_block_number(body)


class ProbeTest(unittest.TestCase):
    def test_success_path(self):
        def transport(url, payload, timeout):
            return json.dumps({'jsonrpc': '2.0', 'id': 1, 'result': '0x10'}).encode()

        result = probe('http://127.0.0.1:8545', transport=transport)
        self.assertTrue(result.ok)
        self.assertEqual(result.block, 16)
        self.assertGreaterEqual(result.latency_ms, 0.0)

    def test_failure_is_captured(self):
        def transport(url, payload, timeout):
            raise OSError('connection refused')

        result = probe('http://127.0.0.1:8545', transport=transport)
        self.assertFalse(result.ok)
        self.assertIn('connection refused', result.error)


class MetricsTest(unittest.TestCase):
    def test_percentile_bounds(self):
        values = [10.0, 20.0, 30.0, 40.0]
        self.assertEqual(percentile(values, 0.0), 10.0)
        self.assertEqual(percentile(values, 1.0), 40.0)
        self.assertEqual(percentile([], 0.5), 0.0)

    def test_freshness_uses_highest_head(self):
        results = [
            ProbeResult('a', True, 12.0, 100),
            ProbeResult('b', True, 9.0, 98),
            ProbeResult('c', False, 5.0, None, 'timeout'),
        ]
        self.assertEqual(freshness(results), {'a': 0, 'b': 2})

    def test_summary_counts_failures(self):
        results = [
            ProbeResult('a', True, 10.0, 100),
            ProbeResult('a', True, 30.0, 100),
            ProbeResult('b', False, 20.0, None, 'boom'),
        ]
        summary = summarize(results)
        self.assertEqual(summary['samples'], 3)
        self.assertEqual(summary['failed'], 1)
        self.assertEqual(summary['median_ms'], 20.0)
        self.assertEqual(summary['head'], 100)


class StoreTest(unittest.TestCase):
    def test_record_and_recent_medians(self):
        connection = sqlite3.connect(':memory:')
        connection.execute(probe_module.SCHEMA)
        rows = record(connection, [ProbeResult('a', True, 11.0, 1)])
        self.assertEqual(rows, 1)
        self.assertEqual(recent_medians(connection), {'a': 11.0})


if __name__ == '__main__':
    unittest.main()
