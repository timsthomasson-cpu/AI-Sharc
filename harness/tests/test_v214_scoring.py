"""Spec v2.14 engine tests, run on the v2.25 engine: points allocation v5
(32 Items; C2.5-C2.8, C5.3, C7.5 added), bands, no Grade F, the No
readable website and identity-not-confirmed caps, the strong-listing C,
read-gap side and reason, 57 rows from v2.25 (51 under v2.21, 50 under v2.19,
51 under v2.15, 48 under v2.14). The v2.15 area cap (2.15-2.21 only) and
S14-S16 are tested in test_v215_area.py.

Covers: 32 scored Items / 100 points with the v5 Category totals; the
A 60+ / B 45-59 / C 30-44 / D below-30 bands; no F anywhere; the No
readable website rule (website-only Items fail, listing Items scored,
grade D, flag, firm-side reasons incl. BLOCKED / JS-ONLY only when both
methods fail); AI Sharc-side reasons unverified (no grade); identity not
confirmed caps at D; 57 rows (7/32/18) with S1-S17 and C3.2; C1.1 zero
reviews Missing; C1.2 needs two figures; C1.4 review volume per platform;
G6.1-G6.3 per platform; C3.3, C4.5, C4.6 statement checks; S7-S13.

Deterministic: pure engine calls on fixture evidence, no network.
Run: python3 -m pytest tests/test_v214_scoring.py
"""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aisharc_harness.rules.engine import (  # noqa: E402
    CATEGORY_POINTS, ITEM_CATALOG, ITEM_ORDER, ITEM_POINTS, LISTING_ITEMS,
    SUGGESTION_CODES, WEBSITE_ONLY_ITEMS, grade_from_points,
    load_audit_definitions, names_are_variants, norm_text, score_audit,
    website_access,
)

DEFS = load_audit_definitions()


def _listing(name="Example Heating", phone="(555) 555-0100"):
    return {"status": "found", "listing": {"name": name, "phone": phone},
            "name_match": True, "phone_match": True, "category_match": True}


def all_pass_evidence() -> dict:
    """Evidence on which every scored Item passes (100 points)."""
    platforms = {
        "google": {"rating": 4.6, "count": 1234, "accessible": True,
                   "identity_match": True},
        "meta": {"rating": 4.6, "count": 120, "accessible": True,
                 "identity_match": True}}
    return {
        "website": {"unreadable": False, "readable": True, "has_website": True},
        "items": {
            "C1.1": {"rating_platforms": copy.deepcopy(platforms)},
            "C1.2": {"website_rating": {"rating": 4.6, "count": 1234},
                     "rating_platforms": copy.deepcopy(platforms)},
            "C1.4": {"review_platforms": copy.deepcopy(platforms)},
            "C2.1": {"town": "Coppell", "zip": "75019",
                     "service_area_page": {"accessible": True, "names_town_zip": True}},
            "C2.2": {"service_area_page": {"accessible": True, "install_repair_separate": True}},
            "C2.3": {"service_area_page": {"accessible": True, "brands_listed": True}},
            "C2.4": {"service_area_page": {"accessible": True, "phone_and_booking": True}},
            "C2.5": {"town": "Coppell", "town_named": True},
            "C2.6": {"searched_zip": "75019",
                     "nearby_places": ["Irving", "Grapevine", "Lewisville", "Carrollton", "Farmers Branch",
                                       "Flower Mound", "Southlake", "Addison", "Euless", "Bedford",
                                       "Valley Ranch"]},
            "C2.7": {"searched_zip": "75019", "nearby_zips": ["75063"]},
            "C2.8": {"firm_zip": "75019", "miles": 0.0, "source": "firm list"},
            "C3.1": {"licence": {"published": True, "number": "TACLB00012345E",
                                 "register": {"accessible": True, "active": True}}},
            "G6.1": _listing(),
            "G6.2": _listing(),
            "G6.3": _listing(),
            "C3.2": {"bbb": {"claim": "A+ accredited", "bbb_org_accessible": True,
                             "accredited": True, "consistent": True}},
            "C3.3": {"accessible": True, "statement": "Licensed and insured",
                     "url": "https://example.com/"},
            "C4.2": {"diagnostic_fee": {"accessible": True, "amount": 79,
                                        "text": "$79 diagnostic fee"}},
            "C4.3": {"free_estimate_install": {"accessible": True, "stated": True,
                                               "text": "Free estimates on installs"}},
            "C4.4": {"free_estimate_repair": {"accessible": True, "stated": True,
                                              "text": "Free estimates on repairs"}},
            "C4.5": {"accessible": True, "statement": "Financing available",
                     "url": "https://example.com/financing"},
            "C4.6": {"accessible": True, "warranty_mentioned": True,
                     "parts_years": 10, "parts_text": "10-year parts warranty",
                     "labour_years": 2, "labour_text": "2-year labor warranty"},
            "C5.1": {"hours": {"accessible": True, "day_by_day": True,
                               "text": "Mon-Fri 8-5, Sat 9-1"}},
            "C5.2": {"hours_consistency": {"accessible": True}},
            "C5.3": {"h247": True, "text": "24/7 emergency service"},
            "C6.1": {"phones": ["(555) 555-0100"]},
            "C6.2": {"founding_years": {"website": 2010, "google": 2010}},
            "G1": {"names": {"website": "Example Heating",
                             "google": "Example Heating",
                             "meta": "Example Heating"}},
            "C7.1": {"robots_txt": {"accessible": True, "exists": True,
                                    "blocked_tokens": []}},
            "C7.2": {"initial_html": {"accessible": True, "missing_facts": []}},
            "C7.3": {"json_ld": {"accessible": True, "present": True}},
            "C7.4": {"sitemap": {"accessible": True, "present": True,
                                 "valid": True, "url": "https://example.com/sitemap.xml"}},
            "C7.5": {"readable": True},
        },
        "levers": {
            "rating_consistency": {"website_rating": {"rating": 4.6, "count": 1234},
                                   "rating_platforms": platforms},
            "booking_route": {"accessible": True, "route": "form",
                              "next_step": "call within 1 hour",
                              "written_quote": "quote in writing before work"},
            "availability": {"accessible": True, "next_appointment": "tomorrow 9am"},
            "price": {"accessible": True, "diagnostic_fee": 79,
                      "price_range": "$79-$149"},
            "brand_coverage": {"accessible": True, "brands_listed": "Trane, Carrier"},
            "dispatch": {"accessible": True, "disclosed_test": "test booking confirmed"},
            "llms_txt": {"accessible": True, "exists": True,
                         "lists_services": True, "lists_area": True},
            "epa_608": {"accessible": True, "trade": "HVAC",
                        "statement": "EPA 608 certified technicians"},
            "rebates": {"accessible": True, "statement": "Oncor rebates available"},
            "bing_apple_maps": {},
            "repair_or_replace": {"accessible": True,
                                  "statement": "Repair or replace? Here is how to decide"},
            "install_estimate_contents": {
                "accessible": True, "trade": "HVAC",
                "covers": {"permits": "permits included", "old_unit_removal": "haul away the old unit",
                           "thermostat": "new thermostat", "ductwork": "ductwork inspection"}},
            "sales_visit_answers": {"accessible": True, "trade": "HVAC",
                                    "answers": ["Manual J load calculation"]},
            "warranty_details": {"accessible": True, "lines": {
                "repair_warranty": True, "registration": True,
                "transferable": True, "claim_line": True}},
            "location_page": {"accessible": True, "url": "https://example.com/coppell-75019/",
                              "title": "AC Repair in Coppell, TX 75019", "term": "75019"},
            "area_structured_data": {"accessible": True, "found": "75019",
                                     "where": "areaServed on https://example.com/"},
            "listing_service_area": {},
            "facebook_pages": {"meta_checked": True, "meta_found": True,
                               "meta_page_url": "https://www.facebook.com/examplehvac/",
                               "page_source": "Meta place", "meta_phone": "+1 972-555-0100",
                               "meta_phone_match": True,
                               "website_phones": ["(972) 555-0100"],
                               "site_links": ["https://www.facebook.com/ExampleHVAC/"],
                               "no_site": False},
        },
        "identity": {"website_name": "Example Heating",
                     "listing_names": {"meta": "Example Heating"},
                     "ties": {"phone": True, "address": False, "licence": False}},
    }


def _fail(ev: dict, item_id: str) -> None:
    """Per-Item mutation that makes the Item fail."""
    it = ev["items"]
    if item_id == "C1.1":
        it["C1.1"] = {"rating_platforms": {}}
    elif item_id == "C1.2":
        it["C1.2"]["website_rating"] = {"rating": 4.9, "count": None}
    elif item_id == "C1.4":
        it["C1.4"] = {"review_platforms": {"google": {"accessible": True, "count": 99,
                                                      "identity_match": True}}}
    elif item_id in ("C2.1", "C2.2", "C2.3", "C2.4"):
        field = {"C2.1": "names_town_zip", "C2.2": "install_repair_separate",
                 "C2.3": "brands_listed", "C2.4": "phone_and_booking"}[item_id]
        it[item_id]["service_area_page"][field] = False
    elif item_id == "C2.5":
        it["C2.5"] = {"town": "Coppell", "town_named": False}
    elif item_id == "C2.6":
        it["C2.6"] = {"searched_zip": "75019", "nearby_places": ["Irving"]}
    elif item_id == "C2.7":
        it["C2.7"] = {"searched_zip": "75019", "nearby_zips": []}
    elif item_id == "C2.8":
        it["C2.8"] = {"firm_zip": "77002", "miles": 230.0, "source": "firm list"}
    elif item_id == "C5.3":
        it["C5.3"] = {"h247": False}
    elif item_id == "C7.5":
        it["C7.5"] = {"readable": False}
    elif item_id == "C3.1":
        it["C3.1"] = {"licence": {"published": False}}
    elif item_id in ("G6.1", "G6.2", "G6.3"):
        it[item_id] = {"status": "absent", "search": "test search"}
    elif item_id == "C3.3":
        it["C3.3"] = {"accessible": True, "statement": None}
    elif item_id == "C4.2":
        it["C4.2"] = {"diagnostic_fee": {"accessible": True}}
    elif item_id == "C4.3":
        it["C4.3"] = {"free_estimate_install": {"accessible": True, "stated": False}}
    elif item_id == "C4.4":
        it["C4.4"] = {"free_estimate_repair": {"accessible": True, "stated": False}}
    elif item_id == "C4.5":
        it["C4.5"] = {"accessible": True, "statement": None}
    elif item_id == "C4.6":
        it["C4.6"] = {"accessible": True, "warranty_mentioned": True,
                      "parts_years": 10, "labour_years": None}
    elif item_id == "C5.1":
        it["C5.1"] = {"hours": {"accessible": True, "day_by_day": False,
                                "partial": True, "text": "Open weekdays"}}
    elif item_id == "C5.2":
        it["C5.2"] = {"hours_consistency": {"accessible": True,
                                            "conflict": "24-hour claim differs"}}
    elif item_id == "C6.1":
        it["C6.1"] = {"phones": ["(555) 555-0100", "(555) 555-0200"]}
    elif item_id == "C6.2":
        it["C6.2"] = {"founding_years": {"website": 2010, "google": 2005}}
    elif item_id == "G1":
        it["G1"] = {"names": {"website": "Example Heating",
                              "google": "Example Heating & Air"}}
    elif item_id == "C7.1":
        it["C7.1"] = {"robots_txt": {"accessible": True, "exists": True,
                                     "blocked_tokens": ["OAI-SearchBot"]}}
    elif item_id == "C7.2":
        it["C7.2"] = {"initial_html": {"accessible": True, "missing_facts": ["phone"]}}
    elif item_id == "C7.3":
        it["C7.3"] = {"json_ld": {"accessible": True, "present": False}}
    elif item_id == "C7.4":
        it["C7.4"] = {"sitemap": {"accessible": True, "present": False}}
    else:  # pragma: no cover
        raise KeyError(item_id)


def score(ev):
    return score_audit("Example Heating", "AC installation and repair",
                       "Coppell, TX 75019", "2026-11-28", ev, DEFS)


def score_with_failures(fail_ids):
    ev = all_pass_evidence()
    for iid in fail_ids:
        _fail(ev, iid)
    return score(ev)


def items(r):
    return {x.item_id: x for x in r.rows if x.row_type == "Item"}


def suggestions(r):
    return {(x.lever_id or x.item_id): x for x in r.rows
            if x.row_type == "Ranking Suggestion"}


class TestAllocation(unittest.TestCase):
    def test_allocation_v5(self):
        self.assertEqual(len(ITEM_POINTS), 31)
        self.assertEqual(sum(ITEM_POINTS.values()), 100)
        self.assertEqual(list(ITEM_CATALOG), list(ITEM_ORDER))
        self.assertEqual(CATEGORY_POINTS, {
            "Reputation": 9, "Area Coverage": 42, "Credentials and Trust": 8,
            "Pricing and Warranty": 15, "Hours and Active Status": 4,
            "Identity and Contact": 8, "Machine Readability": 14})
        for cat, pts in CATEGORY_POINTS.items():
            got = sum(ITEM_POINTS[i] for i, (c, _l) in ITEM_CATALOG.items() if c == cat)
            self.assertEqual(got, pts, cat)
        expected = {"C1.1": 1, "C1.4": 8, "C2.1": 16, "C2.2": 2, "C2.3": 2,
                    "C2.4": 1, "C2.5": 2, "C2.6": 8, "C2.7": 5, "C2.8": 6, "C3.1": 3,
                    "G6.1": 1, "G6.2": 0, "G6.3": 2, "C3.3": 2, "C4.2": 7, "C4.3": 1,
                    "C4.4": 1, "C4.5": 5, "C4.6": 1, "C5.1": 2, "C5.2": 1, "C5.3": 1,
                    "C6.1": 0, "C6.2": 8, "G1": 0, "C7.1": 1, "C7.2": 7, "C7.3": 3,
                    "C7.4": 1, "C7.5": 2}
        self.assertEqual(ITEM_POINTS, expected)
        # Retired: the single G6 Item, C4.1 and C1.3 (codes not reused).
        for retired in ("G6", "C4.1", "C1.3", "C3.2"):
            self.assertNotIn(retired, ITEM_POINTS)

    def test_definitions_cover_every_item_and_suggestion(self):
        for iid in ITEM_ORDER:
            self.assertTrue(DEFS.why("item", iid), iid)
            self.assertEqual(DEFS.items[iid]["points"], ITEM_POINTS[iid], iid)
        for sid in SUGGESTION_CODES:
            self.assertTrue(DEFS.why("lever", sid), sid)
        self.assertNotIn("C4.1", DEFS.items)

    def test_website_only_and_listing_sets_partition(self):
        self.assertEqual(WEBSITE_ONLY_ITEMS | LISTING_ITEMS | {"C3.1"}, set(ITEM_ORDER))
        self.assertFalse(WEBSITE_ONLY_ITEMS & LISTING_ITEMS)
        # Spec v2.25 s.5: listings can reach 22 points, 25 with C3.1.
        self.assertEqual(sum(ITEM_POINTS[i] for i in LISTING_ITEMS), 22)

    def test_all_pass_is_100_A(self):
        r = score_with_failures(())
        self.assertEqual(r.total_points, 100)
        self.assertEqual(r.grade, "A")
        self.assertEqual(r.passed_items, 31)
        self.assertEqual(r.high_issues, 0)
        self.assertEqual(r.spec_version, "2.36")
        self.assertEqual(r.flags, [])


class TestBands(unittest.TestCase):
    def test_grade_from_points_boundaries(self):
        # Spec v2.25 s.8: A 60+, B 45-59, C 30-44, D below 30.
        for pts, letter in ((100, "A"), (60, "A"), (59, "B"), (45, "B"),
                            (44, "C"), (30, "C"), (29, "D"), (0, "D")):
            self.assertEqual(grade_from_points(pts), letter)

    def test_band_edges_via_engine(self):
        # No area cap under v2.25, so C2.1 may fail here.
        base = ["C2.1", "C2.6", "C6.2", "C4.2", "C7.4"]             # 16+8+8+7+1 = 40 lost (C1.1 is an AI Sharc-side gap from v2.35)
        r = score_with_failures(base)
        self.assertEqual((r.total_points, r.grade), (60, "A"))
        r = score_with_failures(base + ["C4.3"])                    # 41 lost
        self.assertEqual((r.total_points, r.grade), (59, "B"))
        more = base + ["C1.4", "C7.2"]                              # 55 lost
        r = score_with_failures(more)
        self.assertEqual((r.total_points, r.grade), (45, "B"))
        r = score_with_failures(more + ["C7.1"])                    # 56 lost
        self.assertEqual((r.total_points, r.grade), (44, "C"))
        keep = {"C2.1", "C2.6", "C2.8"}   # 16+8+6 = 30
        r = score_with_failures([i for i in ITEM_POINTS if i not in keep])
        self.assertEqual((r.total_points, r.grade), (30, "C"))
        keep = {"C2.1", "C2.6", "C2.7"}   # 29
        r = score_with_failures([i for i in ITEM_POINTS if i not in keep])
        self.assertEqual((r.total_points, r.grade), (29, "D"))


class TestRows(unittest.TestCase):
    def test_57_rows(self):
        r = score_with_failures(())
        self.assertEqual(len(r.rows), 57)
        types = [x.row_type for x in r.rows]
        self.assertEqual(types.count("Category result"), 7)
        self.assertEqual(types.count("Item"), 31)
        self.assertEqual(types.count("Ranking Suggestion"), 19)
        self.assertEqual(types.count("Gate"), 0)
        self.assertEqual([x.item_id for x in r.rows if x.row_type == "Item"],
                         list(ITEM_ORDER))
        self.assertEqual([x.seq for x in r.rows], list(range(1, 58)))
        sugg = [x for x in r.rows if x.row_type == "Ranking Suggestion"]
        self.assertEqual([x.code for x in sugg[:18]],
                         ["S%d" % n for n in range(1, 19)])
        self.assertEqual(sugg[-1].item_id, "C3.2")
        self.assertEqual(sugg[-1].label,
                         "C3.2 BBB accreditation and rating consistent with bbb.org")
        cat_rows = [x for x in r.rows if x.row_type == "Category result"]
        self.assertEqual([x.result for x in cat_rows],
                         ["9 of 9 points", "42 of 42 points", "8 of 8 points",
                          "15 of 15 points", "4 of 4 points", "8 of 8 points",
                          "14 of 14 points"])
        # No row ever carries F, and C4.1 is not a row.
        self.assertFalse(any(x.result == "F" for x in r.rows))
        self.assertNotIn("C4.1", [x.item_id for x in r.rows])

    def test_item_rows_carry_points(self):
        r = score_with_failures(["C1.4"])
        by = items(r)
        self.assertEqual((by["C1.1"].points, by["C1.1"].points_available), (1, 1))
        self.assertEqual((by["C1.4"].points, by["C1.4"].points_available), (0, 8))
        self.assertEqual(r.category_scores["Reputation"], 1)


class TestWebsiteAccess(unittest.TestCase):
    def _ev(self, **website):
        ev = all_pass_evidence()
        ev["website"] = website
        return ev

    def assert_flagged(self, r, reason):
        self.assertTrue(r.no_readable_website)
        self.assertEqual(r.access_reason, reason)
        self.assertEqual(r.grade, "D")
        self.assertIn("No readable website", r.flags)
        self.assertFalse(r.unverified)
        self.assertEqual(len(r.rows), 57)
        by = items(r)
        for iid in WEBSITE_ONLY_ITEMS:
            self.assertEqual(by[iid].result, "Not accessible", iid)
            self.assertEqual(by[iid].points, 0, iid)
            # Spec v2.25 rule 2b: a website the firm does not have is a firm-side gap.
            self.assertEqual((by[iid].gap_side, by[iid].gap_reason), ("firm", reason), iid)
        for iid in LISTING_ITEMS:
            self.assertEqual(by[iid].result, "Pass", iid)
            self.assertIsNone(by[iid].gap_side, iid)
        # Listing Items 22 + C3.1 (readable on a listing + register) 3 (v2.25).
        self.assertEqual(r.total_points, 25)
        self.assertEqual(r.points_grade, "D")
        self.assertEqual(r.strong_listing, "no")
        for x in r.rows:
            # S17 Facebook pages is decided from listings, so it is kept (v2.21).
            if x.row_type == "Ranking Suggestion" and x.lever_id not in ("facebook_pages", "rating_consistency"):
                self.assertEqual(x.result, "Not checked")

    def test_firm_side_reasons_flag(self):
        for reason in ("DEAD", "CERT-INVALID"):
            r = score(self._ev(unreadable=True, reason=reason, readable=False,
                               has_website=True, rendered_failed=True))
            self.assert_flagged(r, reason)

    def test_page_read_reasons_flag_even_when_text_was_read(self):
        for reason in ("PARKED", "SUSPENDED", "WRONG-CONTENT"):
            r = score(self._ev(unreadable=False, reason=reason, readable=True,
                               has_website=True))
            self.assert_flagged(r, reason)

    def test_no_website_flag(self):
        r = score(self._ev(has_website=False, readable=False))
        self.assert_flagged(r, "NO-WEBSITE")

    def test_blocked_both_methods_failed_flag(self):
        r = score(self._ev(unreadable=True, reason="BLOCKED", readable=False,
                           has_website=True, rendered_failed=True,
                           rendered_reason=""))
        self.assert_flagged(r, "BLOCKED")

    def test_js_only_both_methods_failed_flag(self):
        r = score(self._ev(unreadable=False, reason="JS-ONLY", readable=False,
                           has_website=True, rendered_failed=True))
        self.assert_flagged(r, "JS-ONLY")

    def test_strong_listing_graded_c(self):
        # Spec v2.25 s.5: a confirmed Google listing with 4.5+ on 100+ reviews.
        ev = self._ev(has_website=False, readable=False)
        ev["strong_listing"] = {"google": {"rating": 4.8, "reviews": 250}}
        r = score(ev)
        self.assertTrue(r.no_readable_website)
        self.assertEqual((r.grade, r.strong_listing, r.strong_listing_platform), ("C", "yes", "google"))
        self.assertIn("strong Google Business Profile listing", r.grade_cap_reason)
        self.assertNotIn("4.8", r.grade_cap_reason)   # the figures are never written out
        d = r.as_dict()
        self.assertEqual((d["strong_listing"], d["strong_listing_platform"]), ("yes", "google"))

    def test_strong_listing_thresholds(self):
        for figs in ({"rating": 4.4, "reviews": 500}, {"rating": 4.9, "reviews": 99}):
            ev = self._ev(has_website=False, readable=False)
            ev["strong_listing"] = {"google": figs}
            r = score(ev)
            self.assertEqual((r.grade, r.strong_listing), ("D", "no"), figs)

    def test_strong_listing_needs_a_confirmed_listing(self):
        ev = self._ev(has_website=False, readable=False)
        ev["items"]["G6.3"] = {"status": "absent", "search": "test search"}
        ev["strong_listing"] = {"yelp": {"rating": 4.9, "reviews": 300}}
        self.assertEqual(score(ev).grade, "D")
        ev = self._ev(has_website=False, readable=False)
        ev["strong_listing"] = {"yelp": {"rating": 4.9, "reviews": 300}}
        r = score(ev)
        self.assertEqual((r.grade, r.strong_listing_platform), ("C", "yelp"))

    def test_strong_listing_not_for_a_readable_website(self):
        ev = all_pass_evidence()
        for iid in ITEM_POINTS:
            if iid not in ("C2.1",):
                _fail(ev, iid)
        ev["strong_listing"] = {"google": {"rating": 4.9, "reviews": 900}}
        r = score(ev)
        self.assertEqual(r.grade, "D")
        self.assertIsNone(r.strong_listing)

    def test_blocked_rendered_not_attempted_is_unverified(self):
        r = score(self._ev(unreadable=False, reason="BLOCKED", readable=False,
                           has_website=True, rendered_failed=False))
        self.assertTrue(r.unverified)
        self.assertEqual(r.grade, "")
        self.assertFalse(r.no_readable_website)

    def test_blocked_rendered_proxy_refused_is_unverified(self):
        r = score(self._ev(unreadable=True, reason="BLOCKED", readable=False,
                           has_website=True, rendered_failed=True,
                           rendered_reason="PROXY-REFUSED"))
        self.assertTrue(r.unverified)
        self.assertEqual(r.unverified_reason, "PROXY-REFUSED")

    def test_ai_sharc_side_is_unverified(self):
        for reason in ("PROXY-REFUSED", "APPROVAL-EXPIRED"):
            r = score(self._ev(unreadable=True, reason=reason, readable=False,
                               has_website=True, rendered_failed=True))
            self.assertEqual(r.grade, "")
            self.assertTrue(r.unverified)
            self.assertEqual(r.unverified_reason, reason)
            self.assertEqual(r.total_points, 0)
            self.assertEqual(len(r.rows), 57)
            self.assertIsNone(r.access_reason)

    def test_unknown_reason_both_failed_is_unverified(self):
        r = score(self._ev(unreadable=True, reason="", readable=False,
                           has_website=True, rendered_failed=True))
        self.assertTrue(r.unverified)
        self.assertEqual(r.unverified_reason, "UNKNOWN")

    def test_render_undecided_is_unverified(self):
        r = score(self._ev(unreadable=False, reason="", readable=False,
                           has_website=True))
        self.assertTrue(r.unverified)
        self.assertEqual(r.unverified_reason, "RENDER-UNDECIDED")

    def test_website_access_function(self):
        self.assertEqual(website_access({"has_website": True, "readable": True}),
                         ("ok", ""))
        self.assertEqual(website_access({"has_website": False}),
                         ("no_readable_website", "NO-WEBSITE"))

    def test_no_grade_F_anywhere(self):
        for website in ({"has_website": False},
                        {"unreadable": True, "reason": "DEAD", "readable": False},
                        {"unreadable": True, "reason": "PROXY-REFUSED", "readable": False}):
            r = score(self._ev(**website))
            self.assertNotEqual(r.grade, "F")
            self.assertNotIn("f_reason", r.as_dict())


class TestIdentity(unittest.TestCase):
    def _ev(self, identity):
        ev = all_pass_evidence()
        ev["identity"] = identity
        return ev

    def test_different_business_no_tie_caps_at_D(self):
        r = score(self._ev({"website_name": "Evoke HVAC Lehi",
                            "listing_names": {"meta": "Bayou City Air"},
                            "ties": {"phone": False, "address": False, "licence": False}}))
        self.assertTrue(r.identity_not_confirmed)
        self.assertEqual(r.grade, "D")
        self.assertEqual(r.total_points, 100)   # total still shown
        self.assertIn("Identity not confirmed", r.flags)
        self.assertTrue(items(r)["G1"].human_review)

    def test_tie_by_phone_is_not_capped(self):
        r = score(self._ev({"website_name": "Evoke HVAC Lehi",
                            "listing_names": {"meta": "Bayou City Air"},
                            "ties": {"phone": True}}))
        self.assertFalse(r.identity_not_confirmed)
        self.assertEqual(r.grade, "A")

    def test_name_variant_is_not_capped(self):
        r = score(self._ev({"website_name": "H-Town AC & Plumbing, inc",
                            "listing_names": {"meta": "H-Town Services"},
                            "ties": {}}))
        self.assertFalse(r.identity_not_confirmed)
        self.assertEqual(r.grade, "A")

    def test_other_location_flag_caps(self):
        r = score(self._ev({"website_name": "Evoke HVAC Lehi",
                            "listing_names": {"meta": "Evoke HVAC"},
                            "ties": {}, "website_other_location": True}))
        self.assertTrue(r.identity_not_confirmed)
        self.assertEqual(r.grade, "D")

    def test_undecided_never_caps(self):
        r = score(self._ev({"website_name": "Example Heating", "listing_names": {}}))
        self.assertFalse(r.identity_not_confirmed)

    def test_both_caps(self):
        ev = self._ev({"website_name": "A", "listing_names": {"meta": "B"}})
        ev["website"] = {"has_website": False}
        r = score(ev)
        # Identity is not tested for a firm with no readable website.
        self.assertTrue(r.no_readable_website)
        self.assertFalse(r.identity_not_confirmed)
        self.assertEqual(r.grade, "D")

    def test_names_are_variants(self):
        self.assertTrue(names_are_variants("H-Town AC & Plumbing, inc", "H-Town Services"))
        self.assertTrue(names_are_variants("Example Heating LLC", "Example Heating"))
        self.assertFalse(names_are_variants("Evoke HVAC Lehi", "Bayou City Air"))
        self.assertFalse(names_are_variants("Comfort Air Pros", "Cool Air Services"))


class TestReputation(unittest.TestCase):
    def _c1(self, item_id, ev_item):
        ev = all_pass_evidence()
        ev["items"][item_id] = ev_item
        return items(score(ev))[item_id]

    def test_c11_zero_reviews_is_missing(self):
        row = self._c1("C1.1", {"rating_platforms": {
            "yelp": {"accessible": True, "rating": 0.0, "count": 0,
                     "url": "https://www.yelp.com/biz/x"},
            "google": {"accessible": False}}})
        self.assertEqual(row.result, "Missing")
        self.assertIn("0 reviews", row.evidence)
        self.assertIn("yelp.com/biz/x", row.evidence)

    def test_c11_no_listing_read_is_not_accessible(self):
        row = self._c1("C1.1", {"rating_platforms": {"google": {"accessible": False}}})
        self.assertEqual(row.result, "Not accessible")

    def test_c11_one_platform_warning_needs_a_review(self):
        row = self._c1("C1.1", {"rating_platforms": {
            "meta": {"accessible": True, "rating": 4.8, "count": 1},
            "google": {"accessible": False}}})
        self.assertEqual(row.result, "Pass with warning")
        self.assertEqual(row.points, 1)

    def test_s18_rating_consistency_needs_two_figures(self):
        # Spec v2.29: C1.2 is Ranking Suggestion S18.
        def s18(ev_lever):
            ev = all_pass_evidence()
            ev["levers"]["rating_consistency"] = ev_lever
            return next(r for r in score(ev).rows if r.lever_id == "rating_consistency")
        row = s18({"website_rating": None, "rating_platforms": {
            "meta": {"accessible": True, "rating": 4.8, "count": 50}}})
        self.assertEqual((row.code, row.result), ("S18", "Not checked"))
        self.assertIsNone(row.gap_side)
        # A 0-review figure does not count as the second figure.
        row = s18({"website_rating": None, "rating_platforms": {
            "meta": {"accessible": True, "rating": 4.8, "count": 50},
            "yelp": {"accessible": True, "rating": 0.0, "count": 0}}})
        self.assertEqual(row.result, "Not checked")
        row = s18({"website_rating": {"rating": 4.8, "count": None},
                   "rating_platforms": {"meta": {"accessible": True, "rating": 4.8, "count": 50}}})
        self.assertEqual(row.result, "Observed")
        row = s18({"website_rating": None, "rating_platforms": {
            "meta": {"accessible": True, "rating": 4.8, "count": 50},
            "yelp": {"accessible": True, "rating": 4.2, "count": 9}}})
        self.assertEqual(row.result, "Observed")
        row = s18({"website_rating": {"rating": 4.9, "count": None}, "rating_platforms": {
            "meta": {"accessible": True, "rating": 4.5, "count": 50}}})
        self.assertEqual(row.result, "Recommendation")

    def test_c14_review_volume(self):
        ok = self._c1("C1.4", {"review_platforms": {
            "google": {"accessible": True, "count": 100, "identity_match": True},
            "yelp": {"accessible": True, "count": 3, "identity_match": True}}})
        self.assertEqual((ok.result, ok.points), ("Pass", 8))
        # Counts are not added together: 60 + 60 is not 100.
        row = self._c1("C1.4", {"review_platforms": {
            "meta": {"accessible": True, "count": 60, "identity_match": True},
            "yelp": {"accessible": True, "count": 60, "identity_match": True}}})
        self.assertEqual(row.result, "Missing")
        # 100+ on a listing that is not the firm's name and phone.
        row = self._c1("C1.4", {"review_platforms": {
            "meta": {"accessible": True, "count": 500, "identity_match": False}}})
        self.assertEqual(row.result, "Missing")
        row = self._c1("C1.4", {"review_platforms": {
            "meta": {"accessible": True, "count": 500, "identity_match": None}}})
        self.assertEqual(row.result, "Not accessible")
        row = self._c1("C1.4", {"review_platforms": {"google": {"accessible": False}}})
        self.assertEqual(row.result, "Not accessible")
        # Birdeye or another platform does not count.
        row = self._c1("C1.4", {"review_platforms": {
            "birdeye": {"accessible": True, "count": 900, "identity_match": True}}})
        self.assertEqual(row.result, "Not accessible")


class TestListingItems(unittest.TestCase):
    def _g6(self, item_id, ev_item):
        ev = all_pass_evidence()
        ev["items"][item_id] = ev_item
        return items(score(ev))[item_id]

    def test_absent_is_fail_not_checked_is_not_confirmed(self):
        for iid in ("G6.1", "G6.2", "G6.3"):
            self.assertEqual(self._g6(iid, {"status": "absent"}).result, "Missing")
            na = self._g6(iid, {"status": "not_checked", "reason": "feed not loaded"})
            self.assertEqual(na.result, "Not accessible")
            self.assertEqual(na.points, 0)
            self.assertEqual(self._g6(iid, {}).result, "Not accessible")

    def test_mismatch_fails_and_unknown_is_not_confirmed(self):
        row = self._g6("G6.2", dict(_listing(), phone_match=False,
                                    mismatch="listing phone differs"))
        self.assertEqual(row.result, "Missing")
        row = self._g6("G6.3", dict(_listing(), category_match=None))
        self.assertEqual(row.result, "Not accessible")

    def test_google_has_no_service_area_test(self):
        row = self._g6("G6.1", dict(_listing(), service_area_shown=True,
                                    service_area_match=False))
        self.assertEqual(row.result, "Pass")
        row = self._g6("G6.2", dict(_listing(), service_area_shown=True,
                                    service_area_match=False))
        self.assertEqual(row.result, "Missing")

    def test_each_platform_one_point(self):
        r = score_with_failures(["G6.1", "G6.3"])
        self.assertEqual(r.category_scores["Credentials and Trust"], 5)   # 8 - 1 - 2 (v2.25)
        self.assertEqual(items(r)["G6.2"].points, 0)                       # G6.2 0 points (v2.25)


class TestStatementItems(unittest.TestCase):
    def _it(self, item_id, ev_item):
        ev = all_pass_evidence()
        ev["items"][item_id] = ev_item
        return items(score(ev))[item_id]

    def test_c33_c45(self):
        for iid in ("C3.3", "C4.5"):
            self.assertEqual(self._it(iid, {"accessible": True, "statement": "x"}).result, "Pass")
            self.assertEqual(self._it(iid, {"accessible": True, "statement": None,
                                            "pages_read": ["https://e.com/"]}).result,
                             "Missing")
            self.assertEqual(self._it(iid, {"accessible": False}).result, "Not accessible")

    def test_c46_needs_parts_and_labour_years(self):
        self.assertEqual(self._it("C4.6", {"accessible": True, "parts_years": 10,
                                           "labour_years": 1}).result, "Pass")
        self.assertEqual(self._it("C4.6", {"accessible": True, "parts_years": 10}).result,
                         "Missing")
        self.assertEqual(self._it("C4.6", {"accessible": True, "labour_years": 2}).result,
                         "Missing")
        self.assertEqual(self._it("C4.6", {"accessible": True,
                                           "warranty_mentioned": True}).result, "Missing")
        self.assertEqual(self._it("C4.6", {"accessible": True}).result, "Missing")


class TestSuggestions(unittest.TestCase):
    def _s(self, sid, ev_lever):
        ev = all_pass_evidence()
        ev["levers"][sid] = ev_lever
        return suggestions(score(ev))[sid]

    def test_all_observed_in_fixture_except_s9_s16(self):
        r = score_with_failures(())
        got = {k: v.result for k, v in suggestions(r).items()}
        self.assertEqual(got.pop("bing_apple_maps"), "Not checked")
        self.assertEqual(got.pop("listing_service_area"), "Not checked")
        self.assertEqual(got.pop("C3.2"), "Not checked")   # v2.19: BBB not read
        self.assertEqual(set(got.values()), {"Observed"})

    # S17 Facebook pages (Spec v2.21 s.9, Tim 2026-12-12)
    def _fb(self, **kw):
        base = {"meta_checked": True, "meta_found": True,
                "meta_page_url": "https://www.facebook.com/109479281336447",
                "page_source": "Meta place", "meta_phone": "+1 713-598-2737",
                "meta_phone_match": True, "website_phones": ["(713) 598-2737"],
                "site_links": [], "no_site": False}
        base.update(kw)
        return self._s("facebook_pages", base)

    def test_s17_observed_linked_and_phone_matches(self):
        row = self._fb(site_links=["https://www.facebook.com/profile.php?id=109479281336447"])
        self.assertEqual(row.result, "Observed")
        self.assertEqual(row.code, "S17")
        self.assertIn("phone matches", row.evidence)

    def test_s17_phone_differs(self):
        row = self._fb(meta_phone="+1 832-617-0866", meta_phone_match=False,
                       site_links=["https://www.facebook.com/109479281336447/"])
        self.assertEqual(row.result, "Recommendation")
        self.assertIn("shows +1 832-617-0866; your website shows (713) 598-2737", row.evidence)

    def test_s17_page_not_linked(self):
        row = self._fb(site_links=[])
        self.assertEqual(row.result, "Recommendation")
        self.assertIn("Link your Facebook page https://www.facebook.com/109479281336447", row.evidence)

    def test_s17_two_named_pages_differ(self):
        row = self._fb(meta_page_url="https://www.facebook.com/A1PlusEPA", page_source="firm list",
                       meta_found=False, meta_phone=None, meta_phone_match=None,
                       site_links=["https://www.facebook.com/A1PlusElectricaltx/"])
        self.assertEqual(row.result, "Recommendation")
        self.assertIn("A1PlusElectricaltx/ (linked from the website)", row.evidence)
        self.assertIn("(on the firm list)", row.evidence)
        self.assertIn("as a local business", row.evidence)

    def test_s17_number_and_name_forms_not_called_unlinked(self):
        row = self._fb(site_links=["https://www.facebook.com/75degreeac/"])
        self.assertEqual(row.result, "Observed")
        self.assertIn("different link forms", row.evidence)

    def test_s17_no_page(self):
        row = self._fb(meta_found=False, meta_page_url="", meta_phone=None,
                       meta_phone_match=None, site_links=[])
        self.assertEqual(row.result, "Recommendation")
        self.assertIn("Set up a Facebook Page", row.evidence)

    def test_s17_meta_place_without_page_link_is_not_told_to_set_up_a_page(self):
        # Fixed 2026-12-12: a Meta place is a Facebook page even when its link is not known.
        row = self._fb(meta_page_url="", meta_place_id="1728299505126512", site_links=[])
        self.assertEqual(row.result, "Recommendation")
        self.assertNotIn("Set up a Facebook Page", row.evidence)
        self.assertIn("Link your Facebook page from your website", row.evidence)
        self.assertIn("Meta place 1728299505126512", row.evidence)

    def test_s17_meta_place_without_page_link_and_site_link(self):
        row = self._fb(meta_page_url="", meta_place_id="1", site_links=["https://www.facebook.com/htowncooling/"])
        self.assertEqual(row.result, "Observed")

    def test_s17_meta_place_without_page_link_phone_differs(self):
        row = self._fb(meta_page_url="", meta_place_id="1", meta_phone="+1 832-000-0000",
                       meta_phone_match=False, site_links=["https://www.facebook.com/x/"])
        self.assertEqual(row.result, "Recommendation")
        self.assertIn("Your Facebook page shows +1 832-000-0000", row.evidence)

    def test_s17_not_checked(self):
        row = self._fb(meta_checked=False, meta_found=False, meta_page_url="",
                       meta_phone=None, meta_phone_match=None, site_links=[])
        self.assertEqual(row.result, "Not checked")

    def test_s17_kept_for_no_readable_website(self):
        ev = all_pass_evidence()
        ev["website"] = dict(ev["website"], accessible=False, reason="NO-WEBSITE")
        ev["levers"]["facebook_pages"] = {
            "meta_checked": True, "meta_found": True,
            "meta_page_url": "https://www.facebook.com/109479281336447",
            "meta_phone": "+1 713-598-2737", "meta_phone_match": True,
            "website_phones": [], "site_links": [], "no_site": True}
        row = suggestions(score(ev))["facebook_pages"]
        self.assertEqual(row.result, "Recommendation")
        self.assertIn("once the business has a website", row.evidence)

    def test_s9_not_checked(self):
        self.assertEqual(self._s("bing_apple_maps", {}).result, "Not checked")
        self.assertEqual(self._s("bing_apple_maps", {
            "bing": {"status": "found", "match": True},
            "apple": {"status": "found", "match": True}}).result, "Observed")

    def test_s7_hvac_only(self):
        self.assertEqual(self._s("epa_608", {"accessible": True, "trade": "Plumbing",
                                             "statement": "EPA 608"}).result,
                         "Not checked")
        self.assertEqual(self._s("epa_608", {"accessible": True, "trade": "HVAC"}).result,
                         "Recommendation")

    def test_s11_needs_all_four_lines(self):
        row = self._s("install_estimate_contents", {
            "accessible": True, "trade": "HVAC",
            "covers": {"permits": "permits included", "thermostat": "thermostat"}})
        self.assertEqual(row.result, "Recommendation")
        self.assertIn("ductwork: not stated", row.evidence)
        # Roofing has its own list from 2026-11-28 (scored like HVAC).
        self.assertEqual(self._s("install_estimate_contents",
                                 {"accessible": True, "trade": "Roofing"}).result,
                         "Recommendation")
        self.assertEqual(self._s("install_estimate_contents",
                                 {"accessible": True, "trade": "Landscaping"}).result,
                         "Not checked")

    def test_s13_needs_all_four_lines(self):
        row = self._s("warranty_details", {"accessible": True, "lines": {
            "repair_warranty": True, "registration": True}})
        self.assertEqual(row.result, "Recommendation")
        self.assertEqual(self._s("warranty_details", {"accessible": False}).result,
                         "Not checked")

    def test_statement_suggestions(self):
        for sid in ("rebates", "repair_or_replace"):
            self.assertEqual(self._s(sid, {"accessible": True}).result, "Recommendation")
            self.assertEqual(self._s(sid, {"accessible": False}).result, "Not checked")
        self.assertEqual(self._s("sales_visit_answers",
                                 {"accessible": True, "trade": "HVAC", "answers": []}).result,
                         "Recommendation")

    def test_suggestions_never_score(self):
        ev = all_pass_evidence()
        for sid in ev["levers"]:
            ev["levers"][sid] = {"accessible": False}
        ev["items"]["C3.2"] = {"bbb": {}}
        r = score(ev)
        self.assertEqual(r.total_points, 100)


class TestCarriedRules(unittest.TestCase):
    def test_norm_text_ac_loosening(self):
        self.assertEqual(norm_text("Texas A/C Pro"), norm_text("Texas AC Pro"))
        self.assertNotEqual(norm_text("Example Heating"), norm_text("Example Heating & Air"))
        self.assertEqual(norm_text("Example Heating LLC"), norm_text("Example Heating"))

    def test_g1_real_word_difference_fails(self):
        r = score_with_failures(["G1"])
        self.assertEqual(items(r)["G1"].result, "Missing")
        self.assertEqual(r.total_points, 100)   # G1 0 points (v2.25)

    def test_c51_24h_claim_passes(self):
        ev = all_pass_evidence()
        ev["items"]["C5.1"] = {"hours": {"accessible": True, "day_by_day": False,
                                         "emergency_claim_verified": True,
                                         "emergency_claim": "24/7 emergency service"}}
        self.assertEqual(items(score(ev))["C5.1"].result, "Pass")

    def test_c71_training_only_block_passes(self):
        ev = all_pass_evidence()
        ev["items"]["C7.1"] = {"robots_txt": {"accessible": True, "exists": True,
                                              "blocked_tokens": ["GPTBot", "Meta-ExternalAgent"]}}
        self.assertEqual(items(score(ev))["C7.1"].result, "Pass")

    def test_c32_not_read_with_link(self):
        # Spec v2.19 s.6.3: bbb.org is not read; C3.2 is Not checked and
        # carries the suggestion and the BBB link, whatever the evidence.
        ev = all_pass_evidence()
        ev["items"]["C3.2"] = {"bbb": {"profile_url": "https://www.bbb.org/us/tx/houston/profile/heating-and-air-conditioning/x-0915-1"}}
        row = score(ev).section_4_suggestions[0]
        self.assertEqual(row.result, "Not checked")
        self.assertIn("Review and respond to any complaints on your BBB profile", row.evidence)
        self.assertIn("https://www.bbb.org/us/tx/houston/profile/", row.evidence)
        ev["items"]["C3.2"] = {"bbb": {"search_url": "https://www.bbb.org/search?find_text=X"}}
        row = score(ev).section_4_suggestions[0]
        self.assertEqual(row.result, "Not checked")
        self.assertIn("https://www.bbb.org/search?find_text=X", row.evidence)
        self.assertIn("https://www.bbb.org/get-listed", row.evidence)

if __name__ == "__main__":
    unittest.main(verbosity=2)
