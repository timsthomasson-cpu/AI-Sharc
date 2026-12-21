"""Dummy firm (Example Heating & Air Conditioning, Final Rev 6 evidence)
re-scored under Spec v2.14 points allocation v3.

The v2.1 dummy evidence is carried over, with the v2.14 Items added as the
dummy card would show them: C1.4 1,234 Google reviews (Pass), G6.1 Google
and G6.2 Meta listings matching, G6.3 Yelp not checked (Not confirmed),
C3.3 'licensed and insured' (Pass), C4.5 no financing stated (Missing),
C4.6 parts and labour years stated (the card's two install lines, Pass).
Result (v2.25, points allocation v5): 53/100, Grade B, 12 High, 20 passed
Items, 57 rows. The v2.25 Items C2.5-C2.8 and C5.3 have no evidence in the
dummy (Missing); C7.5 passes (a readable website). (v2.21 was 72/100, Grade A.) (The dummy card
rebuild to Grade C is card work, not a harness change.)

Run: python3 tests/test_dummy_scoring.py   (also collected by pytest)
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aisharc_harness.rules.engine import score_audit, load_audit_definitions  # noqa: E402

defs = load_audit_definitions()

# Spec v2.35: 53 points earned of 98 checked (G6.3 not read on AI Sharc's side) -> 54.
EXPECTED = {"grade": "B", "points": 54, "high": 11, "passed": 20,
            "category_scores": {"Reputation": 9, "Area Coverage": 21,
                                "Credentials and Trust": 6,
                                "Pricing and Warranty": 3,
                                "Hours and Active Status": 3,
                                "Identity and Contact": 8,
                                "Machine Readability": 3},
            "failed": ["C2.5", "C2.6", "C2.7", "C2.8", "G6.3", "C4.2", "C4.5", "C5.3",
                       "C7.2", "C7.3", "C7.4"]}

_google = {"rating": 4.6, "count": 1234, "accessible": True, "identity_match": True}
_match = {"name_match": True, "phone_match": True, "category_match": True}
ev = {
  "website": {"unreadable": False, "readable": True, "has_website": True},
  "items": {
    "C1.1": {"rating_platforms": {"google": dict(_google)}},
    "C1.2": {"website_rating": {"rating": 4.9, "count": None}, "rating_platforms": {"google": dict(_google)}},
    "C1.3": {"reviews": {"accessible": True}},
    "C1.4": {"review_platforms": {"google": dict(_google)}},
    "C2.1": {"town": "Example Town", "zip": "75000", "service_area_page": {"accessible": True, "names_town_zip": True}},
    "C2.2": {"service_area_page": {"accessible": True, "install_repair_separate": True}},
    "C2.3": {"service_area_page": {"accessible": True, "brands_listed": True}},
    "C2.4": {"service_area_page": {"accessible": True, "phone_and_booking": True}},
    "C3.1": {"licence": {"published": True, "number": "TACLB00012345E", "register": {"accessible": True, "active": True}}},
    "G6.1": dict(_match, status="found", listing={"name": "Example Heating & Air Conditioning", "place_id": "ChIJexample"}),
    "G6.2": dict(_match, status="found", listing={"name": "Example Heating & Air Conditioning", "place_id": "1000"}),
    "G6.3": {"status": "not_checked", "reason": "Yelp search returned nothing"},
    "C3.2": {"bbb": {"claim": "A+ accredited", "bbb_org_accessible": True, "consistent": False, "bbb_org": "B, not accredited"}},
    "C3.3": {"accessible": True, "statement": "Licensed and insured", "url": "https://example.com/"},
    "C4.2": {"diagnostic_fee": {"accessible": True}},
    "C4.3": {"free_estimate_install": {"accessible": True, "stated": True, "text": "Free estimates on installs"}},
    "C4.4": {"free_estimate_repair": {"accessible": True, "stated": True, "text": "Free estimates on repairs"}},
    "C4.5": {"accessible": True, "statement": None, "pages_read": ["https://example.com/"]},
    "C4.6": {"accessible": True, "warranty_mentioned": True, "parts_years": 10, "parts_text": "10-year parts (manufacturer)", "labour_years": 2, "labour_text": "2-year labour (installer)"},
    "C5.1": {"hours": {"accessible": True, "day_by_day": True, "text": "Mon-Fri 8-5, Sat 9-1"}},
    "C5.2": {"hours_consistency": {"accessible": True}},
    "C6.1": {"phones": ["(555) 555-0100"]},
    "C6.2": {"founding_years": {"website": 2010, "google": 2010}},
    "G1": {"names": {"website": "Example Heating & Air Conditioning", "google": "Example Heating & Air Conditioning", "meta": "Example Heating & Air Conditioning"}},
    "C7.1": {"robots_txt": {"accessible": True, "exists": True, "blocked_tokens": []}},
    "C7.2": {"initial_html": {"accessible": True, "missing_facts": ["phone", "service area"]}},
    "C7.3": {"json_ld": {"accessible": True, "present": False}},
    "C7.4": {"sitemap": {"accessible": True, "present": False, "checked_url": "https://example.com/sitemap.xml"}},
  },
  "levers": {
    "booking_route": {"accessible": True, "route": "form", "next_step": "call within 1 hour", "written_quote": "quote in writing before work"},
    "availability": {"accessible": True},
    "price": {"accessible": True},
    "brand_coverage": {"accessible": True, "brands_listed": "Trane, Carrier"},
    "dispatch": {"accessible": True},
    "llms_txt": {"accessible": True},
    "epa_608": {"accessible": True, "trade": "HVAC"},
    "rebates": {"accessible": True},
    "bing_apple_maps": {},
    "repair_or_replace": {"accessible": True},
    "install_estimate_contents": {"accessible": True, "trade": "HVAC", "covers": {}},
    "sales_visit_answers": {"accessible": True, "trade": "HVAC", "answers": []},
    "warranty_details": {"accessible": True, "lines": {"repair_warranty": False, "registration": False, "transferable": False, "claim_line": False}},
  },
  "identity": {"website_name": "Example Heating & Air Conditioning",
               "listing_names": {"meta": "Example Heating & Air Conditioning"},
               "ties": {"phone": True}},
}


def run():
    r1 = score_audit("Example Heating & Air Conditioning", "AC installation and repair", "Example Town, TX 75000", "2026-11-03", ev, defs)
    r2 = score_audit("Example Heating & Air Conditioning", "AC installation and repair", "Example Town, TX 75000", "2026-11-03", ev, defs)
    return r1, r2


def test_dummy_v214():
    r1, r2 = run()
    assert r1.spec_version == "2.35"
    assert json.dumps(r1.as_dict(), sort_keys=True) == json.dumps(r2.as_dict(), sort_keys=True)
    assert r1.grade == EXPECTED["grade"] and r1.total_points == EXPECTED["points"], (r1.grade, r1.total_points)
    assert r1.high_issues == EXPECTED["high"] and r1.passed_items == EXPECTED["passed"]
    assert r1.category_scores == EXPECTED["category_scores"], r1.category_scores
    failed = [x.item_id for x in r1.rows if x.row_type == "Item" and x.result in ("Missing", "Conflict", "Not accessible")]
    assert failed == EXPECTED["failed"], failed
    assert len(r1.rows) == 57
    assert sum(1 for x in r1.rows if x.row_type == "Ranking Suggestion") == 19
    assert {x.item_id: x.result for x in r1.section_4_suggestions} == {"C3.2": "Not checked"}
    assert not r1.flags


if __name__ == "__main__":
    r1, _ = run()
    print("grade:", r1.grade, "| points:", r1.total_points, "/100 | high:", r1.high_issues,
          "| passed items:", r1.passed_items, "| spec_version:", r1.spec_version)
    print("category scores:", r1.category_scores)
    print("failed items:", [(x.item_id, x.result) for x in r1.rows
                            if x.row_type == "Item" and x.result in ("Missing", "Conflict", "Not accessible")])
    print("rows:", len(r1.rows))
    test_dummy_v214()
    print("DUMMY VALIDATION PASSED: %d/100, Grade %s, %d High (Spec v2.25)"
          % (EXPECTED["points"], EXPECTED["grade"], EXPECTED["high"]))
