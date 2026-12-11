"""Spec v2.15 tests (changes approved by Tim 2026-12-01): the area cap (s.8),
C2.1 on any page read (s.6.2), S14-S16 (s.4.3 rule 8, s.9), and the
harness's area evidence (run_audit.area_evidence).

Deterministic: engine and helper calls on fixture evidence, no network.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from test_v214_scoring import score, score_with_failures, all_pass_evidence, items, suggestions  # noqa: E402
from aisharc_harness.rules.engine import (score_audit, load_audit_definitions,  # noqa: E402
                                          FLAG_AREA_NOT_CONFIRMED, SPEC_VERSION)

DEFS = load_audit_definitions()


class TestAreaCap(unittest.TestCase):
    def test_version(self):
        self.assertEqual(SPEC_VERSION, "2.19")

    def test_a_on_points_capped_at_c(self):
        r = score_with_failures(["C2.1"])
        self.assertEqual(r.total_points, 93)
        self.assertEqual(r.points_grade, "A")
        self.assertEqual(r.grade, "C")
        self.assertTrue(r.area_not_confirmed)
        self.assertIn(FLAG_AREA_NOT_CONFIRMED, r.flags)
        self.assertIn("Grade capped at C: Area not confirmed", r.grade_cap_reason)

    def test_b_on_points_capped_at_c(self):
        r = score_with_failures(["C2.1", "C1.1", "C1.2", "C3.1", "C4.2"])   # 100 - 7 - 9 - 9 - 7 - 6 (v2.19)
        self.assertEqual(r.total_points, 62)
        self.assertEqual(r.grade, "C")
        r = score_with_failures(["C2.1", "C1.1", "C1.2", "C3.1", "C4.2", "C4.5", "G6.1", "C2.2", "C2.3"])
        self.assertEqual(r.points_grade, "B")
        self.assertEqual(r.grade, "C")

    def test_c_and_d_unchanged_but_flagged(self):
        fails = ["C2.1", "C1.1", "C1.2", "C3.1", "C4.2", "C5.1", "C7.3", "C2.2", "C2.3", "G6.3"]
        r = score_with_failures(fails)
        self.assertEqual(r.points_grade, "C")
        self.assertEqual(r.grade, "C")
        self.assertIn(FLAG_AREA_NOT_CONFIRMED, r.flags)
        self.assertEqual(r.grade_cap_reason, "")

    def test_pass_has_no_flag(self):
        r = score_with_failures(())
        self.assertFalse(r.area_not_confirmed)
        self.assertEqual(r.flags, [])

    def test_no_readable_website_not_area_flagged(self):
        ev = all_pass_evidence()
        ev["website"] = {"has_website": False, "readable": False}
        r = score(ev)
        self.assertEqual(r.grade, "D")
        self.assertNotIn(FLAG_AREA_NOT_CONFIRMED, r.flags)

    def test_v214_scoring_has_no_area_cap(self):
        ev = all_pass_evidence()
        ev["items"]["C2.1"]["service_area_page"]["names_town_zip"] = False
        r = score_audit("Example Heating", "AC installation and repair", "Coppell, TX 75019",
                        "2026-11-28", ev, DEFS, spec_version="2.14")
        self.assertEqual(r.grade, "A")
        self.assertFalse(r.area_not_confirmed)


class TestC21AnyPage(unittest.TestCase):
    def test_found_on_other_page_passes(self):
        ev = all_pass_evidence()
        ev["items"]["C2.1"]["service_area_page"]["names_town_zip"] = False
        ev["items"]["C2.1"]["found_url"] = "https://example.com/zip-codes/"
        r = score(ev)
        row = items(r)["C2.1"]
        self.assertEqual(row.result, "Pass")
        self.assertIn("https://example.com/zip-codes/", row.evidence)
        self.assertEqual(r.grade, "A")

    def test_not_found_is_missing(self):
        r = score_with_failures(["C2.1"])
        self.assertEqual(items(r)["C2.1"].result, "Missing")


class TestS14toS16(unittest.TestCase):
    def _s(self, sid, lever):
        ev = all_pass_evidence()
        ev["levers"][sid] = lever
        return suggestions(score(ev))[sid]

    def test_s14(self):
        self.assertEqual(self._s("location_page", {"accessible": True, "terms": ["75019"]}).result,
                         "Recommendation")
        self.assertEqual(self._s("location_page", {"accessible": False, "reason": "x"}).result,
                         "Not checked")
        r = self._s("location_page", {"accessible": True, "url": "https://e.com/a", "title": "t",
                                      "term": "Downtown"})
        self.assertEqual((r.result, r.code), ("Observed", "S14"))

    def test_s15(self):
        self.assertEqual(self._s("area_structured_data",
                                 {"accessible": True, "town_only": "llms.txt"}).result, "Recommendation")
        self.assertEqual(self._s("area_structured_data", {"accessible": True}).result, "Recommendation")
        r = self._s("area_structured_data", {"accessible": True, "found": "77002", "where": "llms.txt"})
        self.assertEqual((r.result, r.code), ("Observed", "S15"))

    def test_s16_not_checked_until_readable(self):
        self.assertEqual(self._s("listing_service_area", {}).result, "Not checked")
        self.assertEqual(self._s("listing_service_area",
                                 {"listing_area_includes": "77002", "listing": "Yelp"}).result, "Observed")


class TestAreaEvidence(unittest.TestCase):
    """run_audit.area_evidence on fixture pages (no fetching)."""

    def setUp(self):
        import run_audit
        self.ra = run_audit
        run_audit.set_town_context("Houston", "77002")
        run_audit.AREA_TERMS = [{"term": "Downtown", "term_type": "area_name"},
                                {"term": "Midtown", "term_type": "area_name"},
                                {"term": "Greater Houston", "term_type": "region"}]

    def tearDown(self):
        self.ra.AREA_TERMS = []

    def _pages(self, **over):
        p = {"c2_url": "https://f.com/houston/", "c2_html": "<p>AC repair in Houston</p>",
             "home_url": "https://f.com/", "home_text": "Serving Greater Houston", "home_html": "<title>F</title>",
             "service_url": "https://f.com/houston/", "service_text": "AC repair in Houston",
             "service_html": "<p>AC repair in Houston</p>",
             "contact_url": None, "contact_text": "", "warranty_url": None, "warranty_text": "",
             "llms": {}, "area_pages": []}
        p.update(over)
        return p

    def test_zip_on_area_page_found(self):
        ap = {"url": "https://f.com/areas/", "title": "Areas we serve", "h1": "",
              "text": "Houston ZIP codes: 77002, 77003", "html": "<title>Areas we serve</title>"}
        ev = self.ra.area_evidence(self._pages(area_pages=[ap]), "")
        self.assertEqual(ev["c21"]["found_url"], "https://f.com/areas/")
        self.assertNotIn("url", ev["s14"])

    def test_s14_from_title(self):
        ap = {"url": "https://f.com/downtown/", "title": "AC Repair Downtown Houston", "h1": "",
              "text": "Downtown Houston AC repair", "html": "<title>AC Repair Downtown Houston</title>"}
        ev = self.ra.area_evidence(self._pages(area_pages=[ap]), "")
        self.assertEqual(ev["s14"]["url"], "https://f.com/downtown/")
        self.assertEqual(ev["s14"]["term"], "Downtown")
        self.assertNotIn("found_url", ev["c21"])     # no ZIP anywhere

    def test_s15_area_served_and_town_only(self):
        ld = ('<script type="application/ld+json">{"@type":"HVACBusiness","areaServed":'
              '[{"@type":"City","name":"Houston"}]}</script>')
        ev = self.ra.area_evidence(self._pages(home_html=ld), "")
        self.assertIn("town_only", ev["s15"])
        ld2 = ld.replace('"Houston"}]', '"Houston"},"77002"]')
        ev = self.ra.area_evidence(self._pages(home_html=ld2), "")
        self.assertEqual(ev["s15"]["found"], "77002")

    def test_no_site(self):
        ev = self.ra.area_evidence(None, "no readable website")
        self.assertFalse(ev["s14"]["accessible"])
        self.assertFalse(ev["s15"]["accessible"])


if __name__ == "__main__":
    unittest.main()


class TestGoogleSanitiseKeep(unittest.TestCase):
    """The firm's own page URLs are not cut by the Google redaction (2026-12-01)."""

    def test_own_url_kept_google_value_removed(self):
        from aisharc_harness.evidence import google_places as GP
        read = GP.GoogleRead("found", "2026-12-01T00:00:00-06:00",
                             facts={"website": "https://www.nicksplumbing.com/", "phone": "+17135550100"})
        url = "https://www.nicksplumbing.com/service-area/midtown-plumber"
        text = "Houston, TX 77002 named on %s; Google lists https://www.nicksplumbing.com/ and +17135550100." % url
        out = GP.sanitise(text, read, keep={url})
        self.assertIn(url, out)
        self.assertNotIn("+17135550100", out)
        self.assertIn("Google lists [Google value not stored]", out)
