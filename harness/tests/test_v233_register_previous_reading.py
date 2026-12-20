"""Spec v2.33 amendment (Tim 2026-12-20): an unreadable reference register never lowers a grade."""
from aisharc_harness.rules import engine as E

DEFS = E.load_audit_definitions()


def _c31(reg):
    ev = {"licence": {"published": True, "number": "TACLA119805R", "register": reg}, "trade": "HVAC"}
    return E.check_c31_licence(ev, DEFS)


def test_register_down_no_previous_reading_not_deducted():
    row = _c31({"accessible": False, "reason": "TDLR API HTTP 503"})
    assert row.result == E.PASS_WITH_WARNING
    assert "not deducted" in row.evidence


def test_register_down_previous_active_reading_passes():
    row = _c31({"accessible": True, "active": True, "previous_reading": "2026-12-17", "reason": "TDLR API HTTP 503"})
    assert row.result == E.PASS
    assert "last reading on 2026-12-17" in row.evidence


def test_register_down_previous_inactive_reading_is_missing():
    row = _c31({"accessible": True, "active": False, "previous_reading": "2026-12-17", "reason": "HTTP 503"})
    assert row.result == E.MISSING
