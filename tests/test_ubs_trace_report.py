"""Offline contract for the UBS trace markdown report formatter.

`scripts/ubs_trace.py` turns a UBS JSONL stream into a markdown summary that is
written to ``$GITHUB_STEP_SUMMARY``. ``markdown_table`` is the pure reporting
helper at the heart of that: it maps in-memory finding rows to an exact markdown
string. No file, network, database, credential or live UBS scan is involved --
the fixtures below are plain dicts.

The helper is intentionally loaded by file path rather than ``from scripts
import ubs_trace``: in this fleet a sibling ``scripts`` directory on sys.path can
shadow the repo's namespace package, which would silently test the wrong module.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "ubs_trace_report", ROOT / "scripts" / "ubs_trace.py"
)
ubs_trace = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(ubs_trace)

markdown_table = ubs_trace.markdown_table


def _row(**overrides):
    """Minimal in-memory finding row; every field markdown_table reads."""
    row = {
        "severity": "warning",
        "rule_id": "py.security.rule",
        "path": "app/module.py",
        "line": 1,
        "code": "call(arg)",
    }
    row.update(overrides)
    return row


class UbsMarkdownReport(unittest.TestCase):
    def test_no_new_gating_findings_is_an_explicit_sentence(self):
        self.assertEqual(
            markdown_table([]), "_No new critical or warning findings._"
        )

    def test_critical_row_header_and_badge_exact_shape(self):
        row = _row(
            severity="critical",
            rule_id="py.security.eval",
            path="app/x.py",
            line=42,
            code="eval(user_input)",
        )
        self.assertEqual(
            markdown_table([row]),
            "\n".join([
                "| Severity | Rule | Location | Finding |",
                "| --- | --- | --- | --- |",
                "| **CRITICAL** | `py.security.eval` | `app/x.py:42` | `eval(user_input)` |",
            ]),
        )

    def test_warning_badge_and_permalink_wrapped_location(self):
        row = _row(
            rule_id="py.security.subprocess-timeout",
            path="scripts/ubs_trace.py",
            line=7,
            permalink="https://example.invalid/commit/abc#L7",
        )
        out = markdown_table([row])
        self.assertIn("| warning | `py.security.subprocess-timeout` |", out)
        self.assertIn(
            "[`scripts/ubs_trace.py:7`](https://example.invalid/commit/abc#L7)",
            out,
        )
        self.assertNotIn("CRITICAL", out)

    def test_pipe_and_backticks_are_escaped_inside_the_code_cell(self):
        out = markdown_table([_row(code="a | b `c`")])
        self.assertIn(r"`a \| b 'c'` |", out)

    def test_long_code_truncates_after_escaping(self):
        out = markdown_table([_row(code="x" * 120)])
        # 87 characters kept, then the 3-dot ellipsis (90-char budget).
        self.assertIn("`" + "x" * 87 + "..." + "` |", out)
        self.assertNotIn("x" * 88, out)


if __name__ == "__main__":
    unittest.main()
