"""Spec v2.36 s.4.3 rule 2c (Tim 2026-12-22): an Item AI Sharc could not check takes the firm's last good
reading from the last 45 days, dated; firm-side gaps and carried-over readings are never carried over."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_v214_scoring import DEFS, all_pass_evidence, items  # noqa: E402
from aisharc_harness.rules.engine import GAP_AISHARC, SPEC_VERSION, score_audit  # noqa: E402


def run(e, version=SPEC_VERSION):
    return score_audit("Example Heating", "AC installation and repair", "Coppell, TX 75019",
                       "2026-12-22", e, DEFS, spec_version=version)


def gap_evidence():
    e = all_pass_evidence()
    e["items"]["C2.5"] = {"place_data": False, "reason": "the area pages were not read"}
    return e


class TestCarryOver(unittest.TestCase):
    def test_version(self):
        self.assertEqual(SPEC_VERSION, "2.36")

    def test_good_reading_is_carried_over(self):
        e = gap_evidence()
        e["carried_over"] = {"C2.5": {"result": "Pass", "date": "2026-12-01", "note": "names 4 areas"}}
        r = run(e)
        c = items(r)["C2.5"]
        self.assertEqual(c.result, "Pass")
        self.assertIsNone(c.gap_side)
        self.assertTrue(c.evidence.startswith("Carried over from the audit of 2026-12-01"))
        self.assertEqual((r.points_earned, r.points_checked, r.total_points), (100, 100, 100))

    def test_missing_reading_costs_points(self):
        e = gap_evidence()
        e["carried_over"] = {"C2.5": {"result": "Missing", "date": "2026-12-01", "note": "no areas named"}}
        r = run(e)
        self.assertEqual(items(r)["C2.5"].result, "Missing")
        self.assertEqual((r.points_earned, r.points_checked), (98, 100))

    def test_no_reading_is_left_out(self):
        r = run(gap_evidence())
        self.assertEqual(items(r)["C2.5"].gap_side, GAP_AISHARC)
        self.assertEqual(r.points_checked, 98)

    def test_carried_reading_not_carried_again(self):
        e = gap_evidence()
        e["carried_over"] = {"C2.5": {"result": "Pass", "date": "2026-11-20",
                                      "note": "Carried over from the audit of 2026-11-01 (not re-checked today): x"}}
        self.assertEqual(items(run(e))["C2.5"].gap_side, GAP_AISHARC)

    def test_older_version_ignores_carry_over(self):
        e = gap_evidence()
        e["carried_over"] = {"C2.5": {"result": "Pass", "date": "2026-12-01", "note": "names 4 areas"}}
        self.assertEqual(items(run(e, "2.35"))["C2.5"].gap_side, GAP_AISHARC)


if __name__ == "__main__":
    unittest.main()
