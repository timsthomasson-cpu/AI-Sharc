"""Spec v2.14 runner tests: the text scanners, website-access evidence,
listing category fit, build_evidence end to end on faked fetchers (no
network), the audit-data.json run block, and the harness output accepted
by loader/build_bundle.py (57 rows, 7/32/18, from v2.25)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "loader"))

import run_audit  # noqa: E402
from aisharc_harness.evidence import fetchers as F  # noqa: E402
from aisharc_harness.rules.engine import Evidence, load_audit_definitions, score_audit  # noqa: E402

DEFS = load_audit_definitions()

HOME_HTML = """<html><head><title>Example Heating &amp; Air</title></head><body>
<h1>Example Heating &amp; Air</h1>
<p>AC installation and AC repair in Coppell, TX 75019. Call (555) 555-0100.</p>
<p>Licensed and insured. Financing available with approved credit.</p>
<p>Our warranty: 10-year parts warranty on new equipment and a 2-year labor warranty on every installation.</p>
<p>EPA 608 certified technicians. Ask about Oncor rebates on high-efficiency systems.</p>
<p>Repair or replace? We explain when to repair and when to replace.</p>
<p>Hours: Monday 8am-5pm, Tuesday 8am-5pm, Wednesday 8am-5pm.</p>
<a href="/contact">Contact</a>
</body></html>"""


def _fake_website(html):
    def fetch_website(url):
        return {"initial_html": Evidence("website-html", url, "2026-11-28", exact=html),
                "rendered": None, "rendered_not_attempted": True, "rendered_not_needed": True,
                "unreadable": False, "text": F.html_to_text(html), "initial_via_fallback": False}
    return fetch_website


def _patch(monkeypatch, yelp=None, listing=True):
    monkeypatch.setattr(F, "fetch_website", _fake_website(HOME_HTML))
    monkeypatch.setattr(F, "fetch_url", lambda url, timeout=0: Evidence(
        "website-html", url, "2026-11-28", accessible=False, reason="HTTP 404"))
    monkeypatch.setattr(F, "fetch_robots_txt", lambda root: {"accessible": True, "exists": False,
                                                             "url": root + "/robots.txt"})
    monkeypatch.setattr(F, "fetch_sitemap", lambda root, robots=None: {
        "accessible": True, "present": False, "checked_url": root + "/sitemap.xml"})
    monkeypatch.setattr(F, "fetch_llms_txt", lambda root: {"accessible": True, "exists": False,
                                                           "url": root + "/llms.txt"})
    monkeypatch.setattr(F, "polite_sleep", lambda: None)
    meta = {"place_id": "1000", "name": "Example Heating & Air", "address": {"street": "12 Main St"},
            "city": "Coppell", "phone": "(555) 555-0100", "rating": 4.7, "rating_count": 150,
            "rating_local_count": None, "categories": ["Heating & Air Conditioning Service"],
            "description": "", "opening_hours": [], "is_permanently_closed": False,
            "is_temporarily_closed": False, "links": {}, "website_link": None, "yelp_url": None}
    meta["text"] = ""
    meta["scan"] = run_audit.scan_text("")
    monkeypatch.setattr(run_audit, "fetch_listing", lambda pid, notes, sweep=None: meta if (listing and pid) else None)
    yelp = yelp or {"accessible": False, "platform_status": "absent",
                    "search": "web search: Example Heating & Air Yelp Coppell TX",
                    "reason": "no Yelp business page found"}
    monkeypatch.setattr(run_audit.GY, "collect", lambda *a, **k: {
        "yelp": yelp, "google": {"accessible": False, "reason": "[PROXY-REFUSED] renderer"},
        "reviews": {"accessible": False, "reason": "no review source"}})


FIRM = {"firm_id": "example-heating", "name": "Example Heating & Air", "meta_place_id": "1000",
        "website": "https://example-heating.test/",
        "town": "Coppell", "town_zip": "75019", "trade": "HVAC", "first_task": 1,
        "service_type": "residential"}


def _items(result):
    return {r.item_id: r for r in result.rows if r.row_type == "Item"}


def _sugg(result):
    return {(r.lever_id or r.item_id): r for r in result.rows if r.row_type == "Ranking Suggestion"}


def test_scanners():
    wy = run_audit.scan_warranty_years(
        "Warranty: 10-year parts warranty and a two year labor warranty.")
    assert (wy["parts_years"], wy["labour_years"]) == (10, 2)
    wy = run_audit.scan_warranty_years("Lifetime warranty on all repairs.")
    assert wy["warranty_mentioned"] and not wy["parts_years"] and not wy["labour_years"]
    st = run_audit.scan_v214_statements("We are fully insured. Financing available.")
    assert st["insurance"] and st["financing"]
    st = run_audit.scan_v214_statements("We help with insurance claims. Uninsured drivers. "
                                        "No financing. Ask about rebates.")
    assert st["insurance"] is None and st["financing"] is None
    assert run_audit.scan_v214_statements("EPA 608 certified")["epa_608"]
    assert run_audit.scan_v214_statements("EPA certified techs")["epa_608"] is None
    lines = run_audit.scan_v214_statements(
        "Every installation estimate includes permits, removal of the old unit, a new "
        "thermostat and ductwork inspection.")["estimate_lines"]
    assert all(lines.values()), lines


def test_category_fits_trade_and_street_tie():
    assert run_audit.category_fits_trade(["Heating & Air Conditioning"], "HVAC") is True
    assert run_audit.category_fits_trade(["Contractor"], "Plumbing") is True
    # Spec v2.21 (Tim, 2026-12-12): multi-trade listings that lead with plumbing
    # or electrical fit HVAC; another trade alone still does not.
    assert run_audit.category_fits_trade(["Plumbing Service"], "HVAC") is True
    assert run_audit.category_fits_trade(["Electrician"], "HVAC") is True
    assert run_audit.category_fits_trade(["Roofing Contractor Supply Store"], "HVAC") is True  # 'contractor'
    assert run_audit.category_fits_trade(["Roofer"], "HVAC") is False
    assert run_audit.category_fits_trade([], "HVAC") is None
    assert run_audit._street_in_text("12 Main St, Coppell, TX", "Visit us at 12 Main Street")
    assert not run_audit._street_in_text("12 Main St", "Visit us at 120 Main Street")


def test_website_access_evidence():
    assert run_audit._website_access_evidence(None, None)["reason"] == "NO-WEBSITE"
    shell = {"home_fetch": {"initial_html": Evidence("website-html", "u", exact="<title>x</title>"),
                            "rendered": Evidence("website-rendered", "u", accessible=False,
                                                 reason="rendered-page read failed: timeout"),
                            "rendered_not_attempted": False, "unreadable": False},
             "home_text": None}
    ev = run_audit._website_access_evidence(shell, "https://x.example")
    assert ev["reason"] == "JS-ONLY" and ev["rendered_failed"]
    blocked = {"home_fetch": {"initial_html": Evidence("website-html", "u", accessible=False,
                                                       reason="[BLOCKED] HTTP 403"),
                              "rendered": Evidence("website-rendered", "u", accessible=False,
                                                   reason="[PROXY-REFUSED] refused"),
                              "rendered_not_attempted": False, "unreadable": True},
               "home_text": None}
    ev = run_audit._website_access_evidence(blocked, "https://x.example")
    assert (ev["reason"], ev["rendered_reason"]) == ("BLOCKED", "PROXY-REFUSED")


def test_build_evidence_end_to_end(monkeypatch, tmp_path):
    _patch(monkeypatch)
    evidence, source_map, notes, pages, listing, gy = run_audit.build_evidence(FIRM, {}, "2026-11-28")
    result = score_audit(FIRM["name"], run_audit.QUERY, run_audit.TOWN_ZIP, "2026-11-28",
                         evidence, DEFS)
    it = _items(result)
    assert len(result.rows) == 57
    assert it["C3.3"].result == "Pass"
    assert it["C4.5"].result == "Pass"
    assert it["C4.6"].result == "Pass", it["C4.6"].evidence
    assert it["G6.1"].result == "Not accessible"           # no Places API read yet
    assert it["G6.2"].result == "Pass", it["G6.2"].evidence  # Meta matches
    assert it["G6.3"].result == "Missing"                    # searched, absent
    assert it["C1.1"].result == "Pass with warning"          # Meta only, Google Not accessible
    s18 = next(r for r in result.rows if r.lever_id == "rating_consistency")
    assert s18.result == "Not checked"                       # one figure only (S18, v2.29)
    assert it["C1.4"].result == "Pass"                       # 150 on Meta, name + phone match
    s = _sugg(result)
    assert s["epa_608"].result == "Observed"
    assert s["rebates"].result == "Observed"
    assert s["repair_or_replace"].result == "Observed"
    assert s["bing_apple_maps"].result == "Not checked"
    assert not result.no_readable_website and not result.identity_not_confirmed
    assert result.grade in ("A", "B", "C", "D")

    # Outputs: the run block carries the v2.14 fields, and the loader accepts the file.
    out_dir = tmp_path / "runs" / FIRM["firm_id"]
    delivery = run_audit.check_delivery(pages, FIRM, "2026-11-28")
    run_audit.write_firm_outputs(str(out_dir), FIRM, {}, result, source_map, notes, DEFS,
                                 pages, listing, gy, str(tmp_path / "runs"), delivery)
    audit_file = run_audit.find_output_file(str(out_dir), "audit-data")
    data = json.load(open(audit_file))
    run = data["run"]
    assert run["spec_version"] == "2.29"
    assert run["harness"].startswith("run_audit.py (Spec v2.29)")   # label follows the stamp
    assert run["run_id"].endswith("-v229")
    assert run["no_readable_website"] is False and run["access_reason"] is None
    assert run["identity_not_confirmed"] is False
    assert run["service_type"] == "residential"
    assert len(data["rows"]) == 57
    assert "Gap side" in data["rows"][0] and "Gap reason" in data["rows"][0]
    assert run["strong_listing"] is False
    assert [r["Item"] for r in data["rows"] if r["Row type"] == "Ranking Suggestion"][-1] \
        == "C3.2 BBB accreditation and rating consistent with bbb.org"
    import build_bundle
    res = build_bundle.main(str(tmp_path / "runs"), str(tmp_path / "bundle.json"))
    assert res["rejected"] == [], res["rejected"]
    assert len(res["audits"]) == 1 and not res["audits"][0]["audit"]["historical"]


def test_no_website_firm_scored_from_listings(monkeypatch, tmp_path):
    yelp = {"accessible": True, "platform_status": "found", "url": "https://www.yelp.com/biz/example",
            "name": "Example Heating & Air", "phone": "(555) 555-0100", "address": "12 Main St, Coppell, TX 75019",
            "categories": ["Heating & Air Conditioning/HVAC"], "rating": 4.5, "count": 40,
            "has_install": True, "has_repair": True, "found_by": "web search"}
    _patch(monkeypatch, yelp=yelp)
    firm = dict(FIRM, phone_recorded="(555) 555-0100")
    evidence, source_map, notes, pages, listing, gy = run_audit.build_evidence(
        firm, {"website": None}, "2026-11-28")
    assert pages is None
    result = score_audit(firm["name"], run_audit.QUERY, run_audit.TOWN_ZIP, "2026-11-28",
                         evidence, DEFS)
    it = _items(result)
    assert result.no_readable_website and result.access_reason == "NO-WEBSITE"
    assert result.grade == "D"
    assert "No readable website" in result.flags
    assert it["C2.1"].result == "Not accessible" and it["C7.1"].points == 0
    assert it["G6.2"].result == "Pass" and it["G6.3"].result == "Pass"
    assert it["G1"].result == "Pass"            # Meta and Yelp names agree
    s18 = next(r for r in result.rows if r.lever_id == "rating_consistency")
    assert s18.result == "Observed"  # 4.7 vs 4.5 across platforms (S18 works without a website)
    out_dir = tmp_path / "runs" / firm["firm_id"]
    run_audit.write_firm_outputs(str(out_dir), firm, {}, result, source_map, notes, DEFS,
                                 pages, listing, gy, str(tmp_path / "runs"),
                                 run_audit.check_delivery(pages, firm, "2026-11-28"))
    run = json.load(open(run_audit.find_output_file(str(out_dir), "audit-data")))["run"]
    assert run["no_readable_website"] is True and run["access_reason"] == "NO-WEBSITE"
    import build_bundle
    res = build_bundle.main(str(tmp_path / "runs"), str(tmp_path / "bundle.json"))
    assert res["rejected"] == [], res["rejected"]


def test_yelp_search_failure_is_not_confirmed(monkeypatch):
    _patch(monkeypatch, yelp={"accessible": False, "platform_status": "not_checked",
                              "reason": "web search returned no result text"})
    evidence, *_ = run_audit.build_evidence(FIRM, {}, "2026-11-28")
    result = score_audit(FIRM["name"], run_audit.QUERY, run_audit.TOWN_ZIP, "2026-11-28",
                         evidence, DEFS)
    assert _items(result)["G6.3"].result == "Not accessible"


def test_meta_without_place_id_is_not_confirmed_unless_feed_checked(monkeypatch):
    _patch(monkeypatch, listing=False)
    firm = dict(FIRM, meta_place_id=None)
    evidence, *_ = run_audit.build_evidence(firm, {}, "2026-11-28")
    assert evidence["items"]["G6.2"]["status"] == "not_checked"
    evidence, *_ = run_audit.build_evidence(dict(firm, meta_feed_checked="2026-11-27 Houston feed"),
                                            {}, "2026-11-28")
    assert evidence["items"]["G6.2"]["status"] == "absent"


def test_validate_passes():
    assert run_audit.validate(DEFS)


def test_agent_vendor_product_rejected():
    # Spec v2.14 s.13 "Official audit" (Tim, 2026-11-28): agent audits are
    # retired; a v2.14 audit is the harness audit (AI Sharc / harness).
    import pytest
    try:
        for vendor, product in (("Meta", "Meta AI"), ("OpenAI", "ChatGPT Work"),
                                ("AI Sharc", "MUSE-SPARK"), ("Anthropic", "harness")):
            with pytest.raises(ValueError, match="agent audits"):
                run_audit.set_agent_context(vendor, product)
            assert (run_audit.VENDOR, run_audit.PRODUCT) == ("AI Sharc", "harness")
        run_audit.set_agent_context(" ai sharc ", "Harness")
        assert (run_audit.VENDOR, run_audit.PRODUCT) == ("AI Sharc", "harness")
    finally:
        run_audit.set_agent_context("AI Sharc", "harness")


def test_cli_rejects_agent_vendor(monkeypatch, capsys):
    import pytest
    monkeypatch.setattr(sys, "argv", ["run_audit.py", "--validate", "--vendor", "Meta", "--product", "MUSE-SPARK"])
    with pytest.raises(SystemExit) as exc:
        run_audit.main()
    assert exc.value.code == 2
    assert "agent audits" in capsys.readouterr().err
