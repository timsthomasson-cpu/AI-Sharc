"""Spec v2.35 s.8 (Tim 2026-12-21): Items with an AI Sharc-side read gap cost no points; the total is
scaled to 100 over the points checked; more than 25 points unchecked leaves the audit unverified."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_v214_scoring import all_pass_evidence, items, score, score_with_failures  # noqa: E402
from aisharc_harness.rules.engine import (  # noqa: E402
    GAP_AISHARC, SPEC_VERSION, UNCHECKED_REASON, scaled_total, score_audit)
from test_v214_scoring import DEFS  # noqa: E402


class TestScaledTotal(unittest.TestCase):
    def test_formula(self):
        self.assertEqual(scaled_total(39, 91), 43)      # the draft's example
        self.assertEqual(scaled_total(40, 100), 40)     # nothing unchecked
        self.assertEqual(scaled_total(0, 90), 0)
        self.assertEqual(scaled_total(45, 90), 50)      # exact
        self.assertEqual(scaled_total(1, 2), 50)
        self.assertEqual(scaled_total(57, 92), 62)      # 61.96 -> 62
        self.assertEqual(scaled_total(55, 92), 60)      # 59.78 -> 60

    def test_half_up(self):
        self.assertEqual(scaled_total(1, 8), 13)        # 12.5 -> 13

    def test_version(self):
        self.assertIn(SPEC_VERSION, ("2.35", "2.36"))


class TestEngine(unittest.TestCase):
    def test_no_gap_is_unscaled(self):
        r = score(all_pass_evidence())
        self.assertEqual((r.points_earned, r.points_checked, r.total_points), (100, 100, 100))

    def test_aisharc_gap_is_left_out(self):
        e = all_pass_evidence()
        e["items"]["C2.5"] = {"place_data": False, "reason": "the area pages were not read"}
        r = score(e)
        c25 = items(r)["C2.5"]
        self.assertEqual(c25.gap_side, GAP_AISHARC)
        self.assertEqual(r.points_earned, 98)
        self.assertEqual(r.points_checked, 98)
        self.assertEqual(r.total_points, 100)
        self.assertEqual(r.grade, "A")
        self.assertFalse(r.unverified)

    def test_firm_side_fail_still_costs(self):
        r = score_with_failures(["C2.1"])
        self.assertEqual(r.points_checked, 100)
        self.assertEqual(r.total_points, 84)

    def test_older_version_unscaled(self):
        e = all_pass_evidence()
        e["items"]["C2.5"] = {"place_data": False, "reason": "the area pages were not read"}
        r = score_audit("Example Heating", "AC installation and repair", "Coppell, TX 75019",
                        "2026-11-28", e, DEFS, spec_version="2.29")
        self.assertEqual(r.total_points, 98)

    def test_over_limit_is_unverified(self):
        r = score(all_pass_evidence())
        # Mark Items worth 26 points as AI Sharc-side gaps directly on a fresh audit.
        from aisharc_harness.rules import engine
        e = all_pass_evidence()
        r = score(e)
        self.assertFalse(r.unverified)
        orig = engine.UNCHECKED_LIMIT
        try:
            engine.UNCHECKED_LIMIT = 1
            e["items"]["C2.5"] = {"place_data": False, "reason": "the area pages were not read"}
            r = score(e)
        finally:
            engine.UNCHECKED_LIMIT = orig
        self.assertTrue(r.unverified)
        self.assertEqual(r.unverified_reason, UNCHECKED_REASON)
        self.assertEqual(r.grade, "")


if __name__ == "__main__":
    unittest.main()
