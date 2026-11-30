"""Offline contract for the pure UBS finding-fingerprint helpers.

`scripts/ubs_trace.py` turns a finding into a stable identity
(rule + relative file + normalized code) and a markdown summary. These are pure
string/hash functions over in-memory records: no scanner, no Git history, no
filesystem state, no network. All values below are synthetic fixtures; no real
credential or secret material is used or emitted.

The property under test is the one the module documents as its reason to exist:
a fingerprint must survive a line-number shift and harmless reformatting, yet
must change when the code or rule actually changes.
"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "ubs_trace_under_test", ROOT / "scripts" / "ubs_trace.py"
)
ubs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ubs)

PROJECT = "/home/example/project"


class UbsFingerprintHelpers(unittest.TestCase):
    def test_normalize_code_collapses_whitespace_strips_project_and_punctuation(self):
        raw = f'   {PROJECT}/app/x.py:  TOKEN  =  "synthetic-value"   ;  '
        self.assertEqual(
            ubs.normalize_code(raw, PROJECT),
            '/app/x.py: TOKEN = "synthetic-value"',
        )

    def test_relative_path_strips_project_and_leading_slash(self):
        self.assertEqual(
            ubs.relative_path(f"{PROJECT}/app/db.py", PROJECT), "app/db.py"
        )
        self.assertEqual(ubs.relative_path("outside/other.py", PROJECT), "outside/other.py")
        self.assertEqual(ubs.relative_path("", PROJECT), "")

    def test_fingerprint_survives_line_shift_and_formatting(self):
        record = {"rule_id": "generic-api-key"}
        sample = {
            "file": f"{PROJECT}/app/x.py",
            "code": '  key = "synthetic-1" ;  ',
            "line": 21,
        }
        shifted = {**sample, "line": 99, "code": 'key = "synthetic-1"'}
        self.assertEqual(ubs.fingerprint(record, PROJECT, sample),
                         ubs.fingerprint(record, PROJECT, shifted))

    def test_fingerprint_changes_on_code_rule_or_file(self):
        record = {"rule_id": "generic-api-key"}
        sample = {"file": f"{PROJECT}/app/x.py", "code": 'key = "synthetic-1"', "line": 21}
        base = ubs.fingerprint(record, PROJECT, sample)
        self.assertRegex(base, r"^[0-9a-f]{16}$")
        self.assertNotEqual(base, ubs.fingerprint(
            record, PROJECT, {**sample, "code": 'key = "synthetic-2"'}))
        self.assertNotEqual(base, ubs.fingerprint(
            {"rule_id": "other-rule"}, PROJECT, sample))
        self.assertNotEqual(base, ubs.fingerprint(
            record, PROJECT, {**sample, "file": f"{PROJECT}/app/y.py"}))

    def test_fingerprint_accepts_legacy_rule_key(self):
        sample = {"file": f"{PROJECT}/app/x.py", "code": "x = 1", "line": 1}
        self.assertEqual(
            ubs.fingerprint({"rule": "generic-api-key"}, PROJECT, sample),
            ubs.fingerprint({"rule_id": "generic-api-key"}, PROJECT, sample),
        )

    def test_markdown_table_empty_and_critical_warning_formatting(self):
        self.assertEqual(ubs.markdown_table([]), "_No new critical or warning findings._")
        table = ubs.markdown_table([
            {
                "severity": "critical",
                "rule_id": "generic-api-key",
                "path": "app/x.py",
                "line": 21,
                "code": "a|b `c`",
                "permalink": "https://example.invalid/commit/1",
            },
            {
                "severity": "warning",
                "rule_id": "hardcoded-password",
                "path": "app/y.py",
                "line": 7,
                "code": "plain",
            },
        ])
        self.assertIn("**CRITICAL**", table)
        self.assertIn("warning", table)
        self.assertIn("a\\|b 'c'", table)  # pipe escaped, backtick defused
        self.assertIn("[`app/x.py:21`](https://example.invalid/commit/1)", table)


if __name__ == "__main__":
    unittest.main()
