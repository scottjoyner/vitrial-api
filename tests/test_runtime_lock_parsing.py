"""Pure parsing helpers behind the offline runtime-lock gate.

`scripts/generate_runtime_lock.py --check` is already covered end-to-end by
`test_production_dependencies.py`, but the three string/file primitives it is built
from were not directly pinned. They are the part that decides *which* package a
pinned version belongs to: a normalization regression here silently makes `--check`
compare `sqlalchemy` against `SQLAlchemy`, flag a false drift, or -- worse -- treat
a marker such as `>=` as part of a package name and miss a missing runtime pin.

Everything below is in-memory / tmp_path; no resolver, network or installed package
is involved. `read_pins` is the only helper that touches a file, and it is given a
throwaway file written by the test itself.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "generate_runtime_lock.py"


def _module():
    """Load by path; `scripts/` has no `__init__.py` and must stay import-free."""
    spec = importlib.util.spec_from_file_location("generate_runtime_lock", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


lock = _module()


@pytest.mark.parametrize(
    ("raw", "normalized"),
    [
        ("  Uvicorn  ", "uvicorn"),
        ("Typing_Extensions", "typing-extensions"),
        ("zope.interface", "zope-interface"),
        ("FOO__BAR", "foo--bar"),
        ("pydantic-settings", "pydantic-settings"),
    ],
)
def test_normalize_applies_pep503_lowercase_and_separator_folding(raw, normalized):
    assert lock.normalize(raw) == normalized


@pytest.mark.parametrize(
    ("requirement", "name"),
    [
        ("uvicorn[standard]>=0.32,<1", "uvicorn"),
        ("sqlalchemy[asyncio]>=2.0.36,<3", "sqlalchemy"),
        ("typing_Extensions>=4 ; python_version<'3.12'", "typing-extensions"),
        ("boto3==1.35.0", "boto3"),
        ("zope.interface>=5", "zope-interface"),
        ("foo!=1.2", "foo"),
        ("bar~=2.0", "bar"),
        ("a[b,c]>=1; extra == 'x'", "a"),
    ],
)
def test_requirement_name_strips_extras_markers_and_version_operators(requirement, name):
    assert lock.requirement_name(requirement) == name


def test_declared_runtime_dependencies_are_normalized_names_without_extras():
    declared = lock.declared_runtime_dependencies()
    assert "uvicorn" in declared
    assert "sqlalchemy" in declared
    assert "uvicorn[standard]" not in declared
    assert all(dep == lock.normalize(dep) for dep in declared)


def test_read_pins_skips_comments_and_blank_lines_and_normalizes_names(tmp_path):
    path = tmp_path / "lock.txt"
    path.write_text(
        "# GENERATED FILE -- do not edit by hand.\n\n"
        "  Typing_Extensions == 4.12.2  \n"
        "foo==1.0\n",
        encoding="utf-8",
    )
    assert lock.read_pins(path) == {"typing-extensions": "4.12.2", "foo": "1.0"}


@pytest.mark.parametrize("bad", ["unpinned", "foo = 1.0", "foo>=1.0"])
def test_read_pins_fails_closed_on_an_unpinned_entry(tmp_path, bad):
    path = tmp_path / "bad.txt"
    path.write_text(f"good==2.0\n{bad}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unpinned entry"):
        lock.read_pins(path)
