"""Hermetic contract pins for ``scripts/check_beam_orphans.py::is_test``.

The orphan guard decides which ``.ex``/``.exs`` files count as specifications:
a lib module with a test is allowed to be uncalled while the umbrella is built
bottom-up. ``is_test`` is the pure path predicate behind that decision -- no
filesystem reads, no Elixir toolchain -- so its classification rules and its
fail-closed edges can be pinned in memory.

The helper is loaded from its source path instead of ``from scripts import ...``:
a regular ``scripts`` package elsewhere on ``sys.path`` (observed here:
``/home/scott/auto-finetune/scripts/__init__.py``) shadows this repo's namespace
package, which is a pre-existing import-resolution issue unrelated to this test.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

HELPER = Path(__file__).resolve().parents[1] / "scripts" / "check_beam_orphans.py"


def _load_is_test():
    spec = importlib.util.spec_from_file_location(
        "check_beam_orphans_under_test", HELPER
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.is_test


is_test = _load_is_test()


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        # Classified as a test: a path part is exactly "test".
        ("beam/apps/vitrial_sync/test/admission_test.exs", True),
        ("test/only/thing.exs", True),
        # Classified as a test: the file is exactly test_helper.exs, in any dir.
        ("beam/apps/vitrial_sync/test_helper.exs", True),
        ("lib/test_helper.exs", True),
        ("test_helper.exs", True),
        # A path that is itself the "test" directory.
        ("test", True),
        # Fail closed: a lib module is never a test.
        ("beam/apps/vitrial_sync/lib/vitrial_sync.ex", False),
        ("beam/config/test.exs", False),  # filename suffix alone is not enough
        ("tests/thing.exs", False),  # plural "tests" is not the "test" part
        ("latest/thing.exs", False),  # substring, not an exact path part
        ("contest/thing.exs", False),
        ("lib/test_helper.exs.bak", False),  # exact filename required
        # Fail closed: the helper name as a directory part is not a test file.
        ("test_helper.exs/inner.exs", False),
        ("TEST/thing.exs", False),  # case-sensitive
    ],
)
def test_is_test_classification(path, expected):
    assert is_test(Path(path)) is expected
