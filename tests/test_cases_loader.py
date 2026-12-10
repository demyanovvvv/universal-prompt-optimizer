import hashlib
import tempfile
import unittest
from pathlib import Path

from evals.cases_loader import digest_cases, load_cases, select_cases


class CasesLoaderTests(unittest.TestCase):
    def test_load_and_select_cases(self):
        with tempfile.TemporaryDirectory() as raw:
            path = Path(raw) / "cases.jsonl"
            path.write_text('{"id":"one"}\n{"id":"two"}\n', encoding="utf-8")
            cases = load_cases(path)
        self.assertEqual([case["id"] for case in select_cases(cases, ["two"])], ["two"])

    def test_case_digest_preserves_exact_fixture_bytes(self):
        lf = b'{"id":"one"}\n{"id":"two"}\n'
        crlf = lf.replace(b"\n", b"\r\n")
        self.assertEqual(digest_cases(lf), hashlib.sha256(lf).hexdigest())
        self.assertEqual(digest_cases(crlf), hashlib.sha256(crlf).hexdigest())
        self.assertNotEqual(digest_cases(lf), digest_cases(crlf))

    def test_select_rejects_unknown_ids(self):
        with self.assertRaisesRegex(ValueError, "unknown case"):
            select_cases([{"id": "one"}], ["missing"])


if __name__ == "__main__":
    unittest.main()
