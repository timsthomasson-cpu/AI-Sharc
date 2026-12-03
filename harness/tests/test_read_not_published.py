"""Tim, 2026-12-02 (Spec s.4.3 rule 2): when the audit read the sources and the fact is not published
(licence number, diagnostic fee, free-estimate status, day-by-day hours, founding year), the Item is
Missing with no "Not read" note. Only an Item whose sources could not be read carries that note
(Spec v2.17 rule 2a). Points do not change: both earn 0."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from aisharc_harness.rules import engine as E  # noqa: E402
import test_dummy_scoring as dummy  # noqa: E402

CASES = [
    (E.check_c31_licence, {"licence": {"published": False}}),
    (E.check_c42_diagnostic_fee, {"diagnostic_fee": {"accessible": True}}),
    (E.check_c43_free_estimate_install, {"free_estimate_install": {"accessible": True}}),
    (E.check_c44_free_estimate_repair, {"free_estimate_repair": {"accessible": True}}),
    (E.check_c51_hours_readable, {"hours": {"accessible": True}}),
    (E.check_c62_founding_year, {"founding_years": {}}),
]


def test_read_but_not_published_is_missing_without_not_read_note():
    for fn, ev in CASES:
        row = fn(ev, dummy.defs)
        assert row.result == E.MISSING, (fn.__name__, row.result)
        assert not row.evidence.startswith(E.NOT_READ_PREFIX), (fn.__name__, row.evidence)
        assert row.points == 0


def test_unreadable_page_still_carries_not_read_note(monkeypatch):
    monkeypatch.setenv("AISHARC_NOT_ACCESSIBLE_AS_MISSING", "1")
    row = E.check_c42_diagnostic_fee({"diagnostic_fee": {"accessible": False, "reason": "HTTP 403"}}, dummy.defs)
    assert row.result == E.MISSING and row.evidence.startswith(E.NOT_READ_PREFIX)
