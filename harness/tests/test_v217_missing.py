"""Spec v2.17 §4.3 rule 2 (Tim, 2026-12-03): an Item the audit could not read is recorded as Missing,
with a note that says it was not read. Points do not change."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from aisharc_harness.rules import engine as E  # noqa: E402
import test_dummy_scoring as dummy  # noqa: E402



def _score(flag):
    os.environ["AISHARC_NOT_ACCESSIBLE_AS_MISSING"] = flag
    try:
        return E.score_audit("Example Heating & Air Conditioning", "q", "Example Town, TX 75000", "2026-11-03",
                             dummy.ev, dummy.defs)
    finally:
        os.environ.pop("AISHARC_NOT_ACCESSIBLE_AS_MISSING", None)


def test_unread_items_are_missing_with_note_and_points_unchanged():
    old, new = _score("0"), _score("1")
    assert old.total_points == new.total_points and old.grade == new.grade
    olds = {r.item_id: r for r in old.rows if r.row_type == "Item"}
    na = [i for i, r in olds.items() if r.result == E.NOT_ACCESSIBLE]
    assert na, "the dummy evidence should have at least one unread Item"
    for r in new.rows:
        if r.row_type != "Item":
            continue
        assert r.result != E.NOT_ACCESSIBLE
        if r.item_id in na:
            assert r.result == E.MISSING and r.evidence.startswith(E.NOT_READ_PREFIX)
