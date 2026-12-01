"""Hermetic unit tests for pure helpers in scripts/validate_deployment.py."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import validate_deployment as vd  # noqa: E402


def test_parse_env_skips_blanks_and_comments(tmp_path):
    env = tmp_path / ".env"
    env.write_text("\n   \n# a comment\nKEY=value\n  # indented comment\n", encoding="utf-8")
    assert vd.parse_env(env) == {"KEY": "value"}


def test_parse_env_strips_quotes_and_whitespace(tmp_path):
    env = tmp_path / ".env"
    env.write_text('  A  =  "quoted"  \nB=\'single\'\nC=plain\n', encoding="utf-8")
    assert vd.parse_env(env) == {"A": "quoted", "B": "single", "C": "plain"}


def test_parse_env_preserves_equals_in_value(tmp_path):
    env = tmp_path / ".env"
    env.write_text("URL=postgres://u:p@h/db?x=1\n", encoding="utf-8")
    assert vd.parse_env(env) == {"URL": "postgres://u:p@h/db?x=1"}


def test_parse_env_raises_on_missing_equals(tmp_path):
    env = tmp_path / ".env"
    env.write_text("NOEQUALS\n", encoding="utf-8")
    try:
        vd.parse_env(env)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")


def test_parse_env_empty_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text("", encoding="utf-8")
    assert vd.parse_env(env) == {}


def test_require_present_returns_value_and_does_not_mutate_errors():
    values = {"FOO": "  bar  "}
    errors = []
    result = vd.require(values, "FOO", errors)
    assert result == "bar"
    assert errors == []


def test_require_missing_appends_error_and_returns_empty():
    values = {}
    errors = []
    result = vd.require(values, "MISSING", errors)
    assert result == ""
    assert errors == ["MISSING is required"]


def test_require_blank_value_treated_as_missing():
    values = {"KEY": "   "}
    errors = []
    result = vd.require(values, "KEY", errors)
    assert result == ""
    assert errors == ["KEY is required"]


def test_require_mutates_same_errors_list():
    errors = ["pre-existing"]
    vd.require({}, "X", errors)
    assert errors == ["pre-existing", "X is required"]


def test_looks_placeholder_each_part_triggers():
    for part in vd.PLACEHOLDER_PARTS:
        assert vd.looks_placeholder(f"prefix-{part}-suffix") is True, part


def test_looks_placeholder_case_insensitive():
    assert vd.looks_placeholder("REPLACE_ME") is True
    assert vd.looks_placeholder("Example.Com") is True
    assert vd.looks_placeholder("CHANGEME") is True
    assert vd.looks_placeholder("PASSWORD") is True
    assert vd.looks_placeholder("MINIOADMIN") is True


def test_looks_placeholder_clean_value_false():
    assert vd.looks_placeholder("api.vitrial.invalid") is False
    assert vd.looks_placeholder("ghcr.io/vitrial/api@sha256:" + "a" * 64) is False


def test_host_from_database_url_asyncpg():
    url = "postgresql+asyncpg://user:pass@db.internal.invalid:5432/vitrial"
    assert vd.host_from_database_url(url) == "db.internal.invalid"


def test_host_from_database_url_plain_postgresql():
    url = "postgresql://user:pass@plain.host:5432/db"
    assert vd.host_from_database_url(url) == "plain.host"


def test_host_from_database_url_invalid_returns_none():
    assert vd.host_from_database_url("not-a-url") is None
    assert vd.host_from_database_url("") is None
    assert vd.host_from_database_url("://broken") is None
