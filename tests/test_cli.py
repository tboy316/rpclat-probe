import pathlib
import tempfile
import unittest

from rpclat.cli import build_parser, run


class CliInputTest(unittest.TestCase):
    def test_missing_endpoint_file_exits_two(self):
        args = build_parser().parse_args(['/nonexistent/endpoints.txt'])
        self.assertEqual(run(args), 2)

    def test_comment_only_file_exits_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'endpoints.txt'
            path.write_text('# nothing here\n', encoding='utf-8')
            args = build_parser().parse_args([str(path)])
            self.assertEqual(run(args), 2)

    def test_zero_samples_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'endpoints.txt'
            path.write_text('http://127.0.0.1:8545\n', encoding='utf-8')
            args = build_parser().parse_args([str(path), '--samples', '0'])
            self.assertEqual(run(args), 2)


if __name__ == '__main__':
    unittest.main()
