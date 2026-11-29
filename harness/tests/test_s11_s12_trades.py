"""S11 installation estimate contents and S12 answers to sales-visit
questions per trade (lists approved by Tim 2026-11-28): plumbing,
electrical and roofing are scored like HVAC instead of Not checked. S7
stays HVAC only (Not checked, does not apply, for other trades)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import run_audit  # noqa: E402
from aisharc_harness.rules.engine import (  # noqa: E402
    S11_LINES, check_suggestion_epa_608, check_suggestion_install_estimate,
    check_suggestion_sales_visit, load_audit_definitions)

DEFS = load_audit_definitions()

PAGES = {
    "Plumbing": ("Every water heater installation estimate includes permits and inspection, "
                 "removal and disposal of the old water heater, new valves, supply lines and "
                 "fittings, and patching walls or access openings. "
                 "Tank or tankless? We size your water heater. Camera inspection of the sewer line."),
    "Electrical": ("Our panel upgrade quote includes permits and inspection, utility coordination "
                   "for the meter pull and reconnect, breakers, wiring and materials, and patching "
                   "drywall. We check panel capacity and GFCI and AFCI code updates."),
    "Roofing": ("Your roof replacement estimate includes permits, tear-off and disposal of old "
                "layers, decking replacement at $85 per sheet, and new underlayment, flashing and "
                "ventilation. Free storm damage inspection; we help with insurance claims."),
}


def _lines(trade, text):
    return run_audit.scan_v214_statements(text)["estimate_lines_by_trade"][trade]


def test_each_trade_list_is_read():
    for trade, text in PAGES.items():
        lines = _lines(trade, text)
        assert set(lines) == {k for k, _ in S11_LINES[trade]}
        assert all(lines.values()), (trade, lines)
        assert run_audit.scan_v214_statements(text)["sales_visit_by_trade"][trade], trade


def test_s11_observed_per_trade_and_recommendation_when_a_line_is_missing():
    for trade, text in PAGES.items():
        covers = _lines(trade, text)
        row = check_suggestion_install_estimate(
            {"accessible": True, "trade": trade, "covers": covers}, DEFS)
        assert row.result == "Observed", (trade, row.evidence)
        first = S11_LINES[trade][0][0]
        row = check_suggestion_install_estimate(
            {"accessible": True, "trade": trade, "covers": dict(covers, **{first: None})}, DEFS)
        assert row.result == "Recommendation" and "not stated" in row.evidence
    # Roofing decking needs the per-sheet price; underlayment needs all three words.
    lines = _lines("Roofing", "Estimate includes decking replacement and underlayment and flashing.")
    assert lines["decking_per_sheet"] is None
    assert lines["underlayment_flashing_ventilation"] is None


def test_s12_per_trade():
    for trade, text in PAGES.items():
        answers = run_audit.scan_v214_statements(text)["sales_visit_by_trade"][trade]
        row = check_suggestion_sales_visit({"accessible": True, "trade": trade,
                                            "answers": answers}, DEFS)
        assert row.result == "Observed", (trade, row.evidence)
        assert check_suggestion_sales_visit({"accessible": True, "trade": trade,
                                             "answers": []}, DEFS).result == "Recommendation"
        assert check_suggestion_sales_visit({"accessible": False, "trade": trade,
                                             "reason": "no readable website"}, DEFS).result \
            == "Not checked"


def test_s7_stays_hvac_only():
    for trade in ("Plumbing", "Electrical", "Roofing"):
        row = check_suggestion_epa_608({"accessible": True, "trade": trade,
                                        "statement": "EPA 608"}, DEFS)
        assert row.result == "Not checked" and "Does not apply" in row.evidence


def test_build_evidence_uses_the_firm_trade(monkeypatch):
    from test_run_audit_v214 import FIRM, _patch
    import test_run_audit_v214 as T
    from aisharc_harness.rules.engine import score_audit
    html = "<html><head><title>Example Plumbing</title></head><body><h1>Example Plumbing</h1>" \
           "<p>%s Call (555) 555-0100.</p></body></html>" % PAGES["Plumbing"]
    _patch(monkeypatch)
    monkeypatch.setattr(run_audit.F, "fetch_website", T._fake_website(html))
    firm = dict(FIRM, trade="plumbing", name="Example Plumbing")
    evidence, *_ = run_audit.build_evidence(firm, {}, "2026-11-28")
    assert evidence["levers"]["install_estimate_contents"]["trade"] == "Plumbing"
    result = score_audit(firm["name"], run_audit.QUERY, run_audit.TOWN_ZIP, "2026-11-28",
                         evidence, T.DEFS)
    s = {r.lever_id: r for r in result.rows if r.row_type == "Ranking Suggestion"}
    assert s["install_estimate_contents"].result == "Observed", s["install_estimate_contents"].evidence
    assert s["sales_visit_answers"].result == "Observed"
    assert s["epa_608"].result == "Not checked"
