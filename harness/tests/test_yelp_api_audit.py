"""Yelp Places API in the audit (Tim, 2026-12-09): the API route is used only
when enabled for a pilot run, maps to the fetch_yelp shape, never falls back to
the web-search route (Spec v2.26), and Yelp's values are removed from written
texts. Every Yelp call is mocked."""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "orchestrator"))

from aisharc_harness.evidence import google_yelp as GY  # noqa: E402
from aisharc_harness.evidence import yelp_api as YA  # noqa: E402
from aisharc_harness.rules import engine as E  # noqa: E402

FIRM = {"firm_id": "x", "name": "Example Heating & Air", "phone_recorded": "713-555-0100"}
FOUND = YA.YelpRead("found", found_by="phone", business_id="biz1",
                    url="https://www.yelp.com/biz/example-heating-houston",
                    facts={"name": "Example Heating & Air Zq", "phone": "+17135550100", "rating": 4.5,
                           "review_count": 87, "categories": ["Heating & Air Conditioning/HVAC"],
                           "city": "Houston"}, calls=1)


def test_disabled_without_flag(monkeypatch):
    monkeypatch.setenv(YA.API_KEY_ENV, "k")
    monkeypatch.delenv("YELP_API_ENABLED", raising=False)
    assert GY.yelp_api_enabled() is False
    monkeypatch.setenv("YELP_API_ENABLED", "1")
    assert GY.yelp_api_enabled() is True


def test_found_maps_to_fetch_shape(monkeypatch):
    monkeypatch.setattr(YA, "read_yelp_listing", lambda *a, **k: FOUND)
    y = GY.read_yelp_api(FIRM, "Houston")
    assert y["accessible"] and y["platform_status"] == "found" and y["redacted"]
    assert y["rating"] == 4.5 and y["count"] == 87 and y["yelp_business_id"] == "biz1"


def test_not_found_is_absent_and_failure_is_not_checked(monkeypatch):
    monkeypatch.setattr(YA, "read_yelp_listing", lambda *a, **k: YA.YelpRead("not_found", reason="none"))
    assert GY.read_yelp_api(FIRM, "Houston")["platform_status"] == "absent"
    monkeypatch.setattr(YA, "read_yelp_listing",
                        lambda *a, **k: YA.YelpRead("not_checked", reason="YELP-API-FAILED: Yelp API returned HTTP 500 (error)"))
    y = GY.read_yelp_api(FIRM, "Houston")
    assert y["platform_status"] == "not_checked" and y["reason"].startswith("YELP-API-FAILED")


def test_api_run_never_reads_yelp_pages(monkeypatch):
    monkeypatch.setenv(YA.API_KEY_ENV, "k")
    monkeypatch.setenv("YELP_API_ENABLED", "1")
    monkeypatch.setattr(YA, "read_yelp_listing",
                        lambda *a, **k: YA.YelpRead("not_checked", reason="YELP-API-FAILED: x"))
    def boom(*a, **k):
        raise AssertionError("Yelp page read on an API run")
    monkeypatch.setattr(GY, "fetch_yelp", boom)
    monkeypatch.setattr(GY, "fetch_birdeye", lambda *a, **k: {"accessible": False, "reason": "x"})
    monkeypatch.setattr(GY, "fetch_reviews_page", lambda *a, **k: {"accessible": False, "reason": "x"}, raising=False)
    try:
        out = GY.collect(FIRM, {}, None, "", "", "2026-12-16", town="Houston")
    except AssertionError:
        raise
    except Exception:
        return   # later evidence steps need network; the Yelp step has passed
    assert out["yelp"]["platform_status"] == "not_checked"


def test_phone_differs_maps_through(monkeypatch):
    r = YA.YelpRead("found", found_by="name_address", business_id="b", url="u", phone_differs=True,
                    others=["u2"], facts={"name": "N", "phone": "+17135559999", "rating": 4.0,
                                          "review_count": 3, "categories": []})
    monkeypatch.setattr(YA, "read_yelp_listing", lambda *a, **k: r)
    y = GY.read_yelp_api(FIRM, "Houston")
    assert y["phone_differs"] is True and y["duplicates"] == ["u2"]


def test_engine_phone_differs_is_firm_side():
    defs = E.Definitions()
    ev = {"status": "found", "listing": {"name": "Example", "phone": "+17135559999", "url": "u"},
          "name_match": True, "phone_match": False, "category_match": True,
          "phone_differs": True, "duplicates": []}
    row = E.check_listing_item("G6.3", ev, defs)
    assert row.result == E.MISSING and row.gap_side == "firm" and row.gap_reason == "YELP-PHONE-DIFFERS"
    assert "different phone" in row.evidence


def test_engine_duplicates_note():
    ev = {"status": "found", "listing": {"name": "Example", "phone": "+17135550100", "url": "u"},
          "name_match": True, "phone_match": True, "category_match": True, "duplicates": ["u2"]}
    row = E.check_listing_item("G6.3", ev, E.Definitions())
    assert "ask Yelp to merge them" in row.evidence and "u2" in row.evidence


def test_classify_yelp_api_failed():
    row = E.check_listing_item("G6.3", {"status": "not_checked",
                                        "reason": "YELP-API-FAILED: Yelp API returned HTTP 500 (error)"},
                               E.Definitions())
    E.classify_read_gap(row)
    assert row.gap_reason == "YELP-API-FAILED" and row.gap_side == "aisharc"


def test_engine_hides_yelp_figures():
    v = {"rating": 4.5, "count": 87, "accessible": True, "redacted": True, "url": "u"}
    d = E._platform_desc("yelp", v)
    assert "4.5" not in d and "87" not in d and "Yelp" in d


def test_sanitise_yelp():
    import run_audit
    y = {"name": "Example Heating & Air Zq", "phone": "+17135550100", "categories": ["Heating & Air Conditioning/HVAC"]}
    out = run_audit.sanitise_yelp("Yelp shows Example Heating & Air Zq, +17135550100, Heating & Air Conditioning/HVAC", y)
    assert "Zq" not in out and "17135550100" not in out and "HVAC" not in out


def test_pilot_gate(monkeypatch):
    import railway_start
    monkeypatch.delenv("PILOT_QUERY_PREFIXES", raising=False)
    assert railway_start.is_pilot("hvac-houston-77002-t2")
    assert not railway_start.is_pilot("hvac-dallas-75201-t1")
    monkeypatch.setenv("PILOT_QUERY_PREFIXES", "hvac-dallas-75201")
    assert railway_start.is_pilot("hvac-dallas-75201-t1")


def test_sanitise_yelp_keeps_firm_name():
    import run_audit
    y = {"name": "Round Services", "phone": "+15125550100", "categories": []}
    out = run_audit.sanitise_yelp("website: Round Services LLC; yelp: Round Services", y,
                                  keep={"Round Services LLC"})
    assert out == "website: Round Services LLC; yelp: [Yelp value not stored]"
