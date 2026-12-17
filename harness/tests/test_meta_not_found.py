"""G6.2: a firm the Muse Meta place lookup found no place for is firm side
(Spec v2.25 s.4.3 rule 2b; v2.22 s.13 'no Meta place found')."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from aisharc_harness.rules import engine  # noqa: E402
from aisharc_harness.rules.engine import Definitions  # noqa: E402


def _defs():
    return Definitions()


def test_not_found_is_firm_side():
    row = engine.check_g62_meta({"status": "absent",
                                 "search": "Muse Meta place lookup by-firm-x: no place found"}, _defs())
    assert row.result == engine.MISSING
    assert (row.gap_side, row.gap_reason) == ("firm", "NO-META-PLACE")
    assert "Facebook Page" in row.evidence


def test_not_looked_up_stays_aisharc_side():
    row = engine.check_g62_meta({"status": "not_checked",
                                 "reason": "no Meta place ID, and the Meta place feed for the "
                                           "area has not been checked for this firm"}, _defs())
    engine.classify_read_gap(row)
    assert row.gap_reason == "META-NOT-LOOKED-UP"
