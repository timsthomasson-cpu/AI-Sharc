"""Spec v2.25 tests (approved by Tim 2026-12-15): the area Items C2.5-C2.8
from the place record and tx_zips (s.6.11), C5.3 and C7.5, the read-gap side
and reason (s.4.3 rule 2b), and the Google search by name and street address
(s.4.3 rule 2, GOOGLE-PHONE-DIFFERS).

Deterministic: engine and helper calls on fixture evidence, no network.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from test_v214_scoring import all_pass_evidence, items, score  # noqa: E402
from aisharc_harness.rules import area_items  # noqa: E402
from aisharc_harness.rules.engine import (  # noqa: E402
    GAP_AISHARC, GAP_FIRM, MISSING, NOT_READ_PREFIX, Row, classify_read_gap,
)
from aisharc_harness.evidence import google_places as GP  # noqa: E402


def _place(norm, kinds=("place",)):
    return {"norm": norm, "kinds": list(kinds)}


class TestAreaItems(unittest.TestCase):
    def test_distances(self):
        self.assertEqual(area_items.miles_between_zips("77002", "77002"), 0.0)
        d = area_items.miles_between_zips("77002", "77019")
        self.assertTrue(d is not None and d < 10, d)
        self.assertGreater(area_items.miles_between_zips("77002", "75019"), 200)
        self.assertIsNone(area_items.miles_between_zips("77002", "00000"))

    def test_houston_record(self):
        rec = {"sa_places": [_place("houston"), _place("bellaire"), _place("pasadena"),
                             _place("katy"), _place("austin")],
               "sa_zips_explicit": ["77019", "78701"], "address_zip": "77019"}
        ev = area_items.area_item_evidence(rec, "Houston", "77002", None)
        self.assertTrue(ev["C2.5"]["town_named"])
        self.assertIn("bellaire", ev["C2.6"]["nearby_places"])
        self.assertNotIn("houston", ev["C2.6"]["nearby_places"])   # the town itself is C2.5
        self.assertNotIn("austin", ev["C2.6"]["nearby_places"])    # more than 25 miles
        self.assertEqual(ev["C2.7"]["nearby_zips"], ["77019"])      # 78701 is Austin
        self.assertEqual(ev["C2.8"]["firm_zip"], "77019")           # from the website address
        self.assertEqual(ev["C2.8"]["source"], "address on the website")
        self.assertLess(ev["C2.8"]["miles"], 10)

    def test_neighbourhood_alias_names_the_town(self):
        rec = {"sa_places": [_place("montrose", kinds=("alias",))], "sa_zips_explicit": []}
        ev = area_items.area_item_evidence(rec, "Houston", "77002", "77002")
        self.assertTrue(ev["C2.5"]["town_named"])

    def test_no_place_data(self):
        ev = area_items.area_item_evidence(None, "Houston", "77002", None)
        self.assertFalse(ev["C2.5"]["place_data"])
        self.assertIsNone(ev["C2.8"]["firm_zip"])

    def test_engine_rows(self):
        e = all_pass_evidence()
        e["items"]["C2.6"]["nearby_places"] = e["items"]["C2.6"]["nearby_places"][:10]
        e["items"]["C2.5"] = {"place_data": False, "reason": "the area pages were not read"}
        e["items"]["C5.3"] = {"h247": False}
        by = items(score(e))
        self.assertEqual(by["C2.6"].result, MISSING)                # 10 is below 11
        self.assertEqual(by["C5.3"].result, MISSING)
        self.assertEqual(by["C7.5"].result, "Pass")
        # Not read: Not accessible in the rule tests (recorded as Missing with the "Not read" note in audits).
        self.assertIn(by["C2.5"].result, ("Not accessible", MISSING))
        self.assertIn("No place data", by["C2.5"].evidence)
        self.assertEqual((by["C2.5"].gap_side, by["C2.5"].gap_reason), (GAP_AISHARC, "NOT-READ"))
        self.assertIsNone(by["C2.6"].gap_side)                      # read: a finding about the firm


class TestReadGaps(unittest.TestCase):
    def _row(self, item_id, note, result=MISSING):
        r = Row(0, "Item", item_id, result, NOT_READ_PREFIX + note, "", item_id=item_id)
        return r

    def test_rules(self):
        cases = [
            ("C4.2", "No readable website (DEAD: ...)", "DEAD", (GAP_FIRM, "DEAD")),
            ("C4.2", "audit unverified (PROXY-REFUSED)", None, (GAP_AISHARC, "AUDIT-UNVERIFIED")),
            ("G6.2", "Meta place could not be checked: no Meta place ID", None,
             (GAP_AISHARC, "META-NOT-LOOKED-UP")),
            ("G6.2", "Meta place feed did not answer", None, (GAP_AISHARC, "META-NOT-READ")),
            ("G6.1", "Google Business Profile could not be checked: several candidates", None,
             (GAP_AISHARC, "NO-SINGLE-MATCH")),
            ("G6.1", "a Google listing whose name and street address match the firm was found", None,
             (GAP_FIRM, "GOOGLE-PHONE-DIFFERS")),
            ("G6.3", "Yelp returned HTTP 403", None, (GAP_AISHARC, "YELP-BLOCKED")),
            ("C1.4", "No review count readable on Google, Meta or Yelp", None,
             (GAP_AISHARC, "NO-LISTING-CONFIRMED")),
            ("C7.4", "sitemap.xml returned HTTP 404", None, (GAP_FIRM, "NO-SITEMAP")),
            ("C7.2", "the homepage could not be fetched", None, (GAP_AISHARC, "PAGE-NOT-READ")),
        ]
        for iid, note, nrw, want in cases:
            r = self._row(iid, note)
            classify_read_gap(r, nrw)
            self.assertEqual((r.gap_side, r.gap_reason), want, (iid, note))

    def test_read_items_untouched(self):
        r = Row(0, "Item", "C4.2", MISSING, "Diagnostic fee not published.", "", item_id="C4.2")
        classify_read_gap(r, None)
        self.assertIsNone(r.gap_side)


class TestGoogleAddressSearch(unittest.TestCase):
    def setUp(self):
        self._ts = GP.text_search

    def tearDown(self):
        GP.text_search = self._ts

    def test_name_and_street_match_phone_differs(self):
        # v2.27: settled as the firm's listing (phone differs), no review queue.
        place = {"id": "ChIJx", "displayName": {"text": "Bayou City Air"},
                 "formattedAddress": "1200 Main St, Houston, TX 77002, USA",
                 "nationalPhoneNumber": "(713) 555-0199"}
        GP.text_search = lambda q, key: (True, [place], "")
        details = GP._details
        GP._details = lambda pid, src, key, search: GP.GoogleRead(
            "found", "2026-12-16T07:00:00-06:00", search=search, place_id=pid, place_id_source=src)
        try:
            read = GP.GoogleRead("not_checked", "2026-12-15T07:00:00-06:00", search="name; phone")
            out = GP._with_address_search(read, "Bayou City Air", "Houston", "1200 Main St",
                                          ["(713) 555-0100"], ["https://bayoucityair.example/"], "k")
        finally:
            GP._details = details
        self.assertTrue(out.found and out.phone_differs)
        self.assertIsNone(out.review_queue)
        self.assertIn("address search: Bayou City Air, 1200 Main St, Houston, TX", out.search)

    def test_no_results_is_absent(self):
        GP.text_search = lambda q, key: (True, [], "")
        read = GP.GoogleRead("not_checked", "2026-12-15T07:00:00-06:00", search="name; phone")
        out = GP._with_address_search(read, "Bayou City Air", "Houston", "1200 Main St", [], [], "k")
        self.assertEqual(out.status, "absent")

    def test_one_call_only_and_needs_a_street(self):
        calls = []
        GP.text_search = lambda q, key: (calls.append(q), (True, [], ""))[1]
        read = GP.GoogleRead("not_checked", "2026-12-15T07:00:00-06:00")
        GP._with_address_search(read, "X", "Houston", None, [], [], "k")
        self.assertEqual(calls, [])
        out = GP._with_address_search(read, "X", "Houston", "1 Main St", [], [], "k")
        GP._with_address_search(out, "X", "Houston", "1 Main St", [], [], "k")
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
