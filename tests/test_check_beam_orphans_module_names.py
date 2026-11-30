"""Offline contract pin for `check_beam_orphans.module_names` (R74).

Pure str->str helper: no file, network, DB or subprocess I/O. Loaded by absolute
file path to avoid the `scripts` namespace-package shadow seen on this fleet.
No production code is changed.
"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_beam_orphans.py"

_spec = importlib.util.spec_from_file_location("check_beam_orphans_r74", SCRIPT)
module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(module)
module_names = module.module_names


class ModuleNamesTest(unittest.TestCase):
    def test_prefixed_apps_map_to_umbrella_root(self):
        # The leading `vitrial_` must be stripped exactly once. Leaving it in
        # yields VitrialVitrialSync, which matches nothing and silently empties
        # the orphan guard's root set (see the helper's own docstring).
        self.assertEqual(module_names("vitrial_sync"), "VitrialSync")
        self.assertEqual(module_names("vitrial_web"), "VitrialWeb")
        self.assertEqual(module_names("vitrial_delivery"), "VitrialDelivery")
        self.assertEqual(module_names("vitrial_auth"), "VitrialAuth")

    def test_unprefixed_name_still_camelcases(self):
        self.assertEqual(module_names("sync"), "VitrialSync")

    def test_multiword_bare_name_camelcases_each_segment(self):
        self.assertEqual(module_names("vitrial_foo_bar"), "VitrialFooBar")

    def test_double_prefix_is_not_specially_collapsed(self):
        self.assertEqual(module_names("vitrial_vitrial_sync"), "VitrialVitrialSync")

    def test_empty_bare_name_yields_bare_vitrial(self):
        self.assertEqual(module_names("vitrial_"), "Vitrial")
        self.assertEqual(module_names(""), "Vitrial")


if __name__ == "__main__":
    unittest.main()
