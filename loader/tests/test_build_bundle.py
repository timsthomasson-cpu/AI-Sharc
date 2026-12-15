"""Tests for loader/build_bundle.py (harness audits, Spec v2.14 §13)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build_bundle as b  # noqa: E402

TS = "20261128T101500-0600"
CHECKED_AT = "2026-11-28T10:15:00-06:00"
NAME = "examplehvac__hvac-houston-77002-t2__aisharc-harness__%s__audit-data.json" % TS


def rows(n_cat, n_item, n_sugg):
    out, seq = [], 0
    for _ in range(n_item):
        seq += 1
        out.append({"#": seq, "Row type": "Item", "Item result": "Pass", "Source URL": "https://example.com/",
                    "Item": "C1.1 Rating and review count readable"})
    for _ in range(n_cat):
        seq += 1
        out.append({"#": seq, "Row type": "Category result", "Item result": "3 of 22 points"})
    for _ in range(n_sugg):
        seq += 1
        out.append({"#": seq, "Row type": "Ranking Suggestion", "Item result": "Not checked"})
    return out


def run_block(version="2.14", **over):
    r = {"run_id": "r1", "firm_id": "examplehvac", "firm": "Example HVAC", "query": "Find all HVAC firms ...",
         "query_id": "hvac-houston-77002-t2", "town_zip": "Houston, TX 77002", "checked_at": CHECKED_AT,
         "spec_version": version, "vendor": "AI Sharc", "product": "harness", "evidence_source": "runs/x"}
    if version in ("2.14", "2.15", "2.19", "2.21", "2.25"):
        r.update({"no_readable_website": False, "access_reason": None, "identity_not_confirmed": False,
                  "service_type": "residential"})
    r.update(over)
    return r


class BuildBundle(unittest.TestCase):
    def build(self, run, rws, summary=None):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, NAME), "w") as fh:
            json.dump({"run": run, "rows": rws}, fh)
        with open(os.path.join(d, NAME.replace("__audit-data.json", "__summary.json")), "w") as fh:
            json.dump(summary or {}, fh)
        return b.main(d, os.path.join(tempfile.mkdtemp(), "bundle.json"))

    def test_v225_57_rows_accepted_with_gaps_and_strong_listing(self):
        # Spec v2.25 §13: 57 rows (7/32/18); gap side and reason per row; strong listing yes/no and platform.
        rws = rows(7, 32, 18)
        rws[0].update({"Gap side": "firm", "Gap reason": "NO-WEBSITE"})
        res = self.build(run_block("2.25", no_readable_website=True, access_reason="NO-WEBSITE",
                                   strong_listing=True, strong_listing_platform="google"), rws)
        self.assertEqual(res["rejected"], [])
        a = res["audits"][0]
        self.assertEqual(len(a["rows"]), 57)
        self.assertEqual((a["rows"][0]["gap_side"], a["rows"][0]["gap_reason"]), ("firm", "NO-WEBSITE"))
        self.assertEqual((a["audit"]["strong_listing"], a["audit"]["strong_listing_platform"]), (True, "google"))

    def test_v225_with_51_rows_rejected(self):
        res = self.build(run_block("2.25"), rows(7, 26, 18))
        self.assertIn("expected 57 (7/32/18)", "; ".join(res["rejected"][0]["problems"]))

    def test_v221_51_rows_accepted(self):
        # Spec v2.21 §13: 51 rows (7/26/18), S17 Facebook pages added.
        res = self.build(run_block("2.21"), rows(7, 26, 18))
        self.assertEqual(res["rejected"], [])
        self.assertEqual(len(res["audits"][0]["rows"]), 51)
        self.assertFalse(res["audits"][0]["audit"]["historical"])

    def test_v221_with_50_rows_rejected(self):
        res = self.build(run_block("2.21"), rows(7, 26, 17))
        self.assertIn("expected 51 (7/26/18)", "; ".join(res["rejected"][0]["problems"]))

    def test_v219_50_rows_accepted(self):
        # Spec v2.19 §13: 50 rows (7/26/17), C1.3 retired.
        res = self.build(run_block("2.19"), rows(7, 26, 17))
        self.assertEqual(res["rejected"], [])
        self.assertEqual(len(res["audits"][0]["rows"]), 50)
        self.assertFalse(res["audits"][0]["audit"]["historical"])

    def test_v219_with_51_rows_rejected(self):
        res = self.build(run_block("2.19"), rows(7, 27, 17))
        self.assertIn("expected 50 (7/26/17)", "; ".join(res["rejected"][0]["problems"]))

    def test_v215_51_rows_accepted(self):
        # Spec v2.15 §13: 51 rows (7/27/17) with S14-S16.
        res = self.build(run_block("2.15"), rows(7, 27, 17))
        self.assertEqual(res["rejected"], [])
        self.assertEqual(len(res["audits"][0]["rows"]), 51)
        self.assertFalse(res["audits"][0]["audit"]["historical"])

    def test_v215_with_48_rows_rejected(self):
        res = self.build(run_block("2.15"), rows(7, 27, 14))
        self.assertIn("expected 51 (7/27/17)", "; ".join(res["rejected"][0]["problems"]))

    def test_v215_agent_audit_rejected(self):
        res = self.build(run_block("2.15", vendor="OpenAI", product="ChatGPT"), rows(7, 27, 17))
        self.assertIn("agent audits are retired", "; ".join(res["rejected"][0]["problems"]))

    def test_v214_48_rows_accepted_with_run_fields(self):
        res = self.build(run_block(), rows(7, 27, 14))
        self.assertEqual(res["rejected"], [])
        a = res["audits"][0]
        self.assertEqual(len(a["rows"]), 48)
        self.assertFalse(a["audit"]["historical"])
        self.assertEqual(a["audit"]["no_readable_website"], False)
        self.assertIsNone(a["audit"]["access_reason"])
        self.assertEqual(a["audit"]["identity_not_confirmed"], False)
        self.assertEqual(a["firm"]["service_type"], "residential")

    def test_v214_no_readable_website(self):
        res = self.build(run_block(no_readable_website=True, access_reason="NO-WEBSITE"), rows(7, 27, 14))
        self.assertEqual(res["rejected"], [])
        self.assertEqual(res["audits"][0]["audit"]["access_reason"], "NO-WEBSITE")
        self.assertTrue(res["audits"][0]["audit"]["no_readable_website"])

    def test_v214_bad_run_fields_rejected(self):
        bad = [run_block(no_readable_website=True, access_reason="PROXY-REFUSED"),
               run_block(no_readable_website=False, access_reason="DEAD"),
               run_block(identity_not_confirmed="no"),
               run_block(service_type="industrial")]
        missing = run_block()
        del missing["access_reason"]
        bad.append(missing)
        for run in bad:
            res = self.build(run, rows(7, 27, 14))
            self.assertEqual(len(res["rejected"]), 1, run)

    def test_v214_with_36_rows_rejected(self):
        res = self.build(run_block(), rows(7, 21, 8))
        self.assertEqual(len(res["rejected"]), 1)
        self.assertIn("expected 48 (7/27/14)", "; ".join(res["rejected"][0]["problems"]))

    def test_historical_36_rows_still_accepted(self):
        for v in ("2.1", "2.3", "2.5", "2.6"):
            res = self.build(run_block(v), rows(7, 21, 8),
                             summary={"f_reason": "DEAD", "website_unreadable": True})
            self.assertEqual(res["rejected"], [], v)
            a = res["audits"][0]["audit"]
            self.assertTrue(a["historical"])
            self.assertEqual(a["f_reason"], "DEAD")
            self.assertFalse(a["no_readable_website"])

    def test_historical_with_48_rows_rejected(self):
        res = self.build(run_block("2.6"), rows(7, 27, 14))
        self.assertEqual(len(res["rejected"]), 1)

    def test_unknown_version_rejected(self):
        res = self.build(run_block("2.13"), rows(7, 21, 8))
        self.assertEqual(len(res["rejected"]), 1)
        self.assertIn("not accepted", res["rejected"][0]["problems"][0])

    def test_v214_agent_audit_rejected(self):
        # Spec v2.14 §13 (Tim, 2026-11-28): agent audits are retired; a 2.14 audit is the harness audit.
        for vendor, product in (("Meta", "MUSE-SPARK"), ("OpenAI", "ChatGPT Work"), ("AI Sharc", "Claude"),
                                ("Anthropic", "harness")):
            res = self.build(run_block(vendor=vendor, product=product), rows(7, 27, 14))
            self.assertEqual(len(res["rejected"]), 1, (vendor, product))
            self.assertIn("agent audits are retired", "; ".join(res["rejected"][0]["problems"]))

    def test_v214_harness_vendor_case_insensitive(self):
        res = self.build(run_block(vendor="ai sharc", product="Harness"), rows(7, 27, 14))
        self.assertEqual(res["rejected"], [])

    def test_historical_agent_audit_still_accepted(self):
        # Pre-2.14 agent audits stay loadable as historical test data (not re-graded).
        res = self.build(run_block("2.6", vendor="Meta", product="MUSE-SPARK"), rows(7, 21, 8))
        self.assertEqual(res["rejected"], [])
        self.assertTrue(res["audits"][0]["audit"]["historical"])

    def test_unread_missing_without_source_accepted(self):
        # Spec v2.17: an unread Item is Missing with the "Not read" note and no source URL (Tim, 2026-12-03).
        rws = rows(7, 27, 17)
        rws[0].update({"Item result": "Missing", "Source URL": "",
                       "Evidence note": "Not read (recorded as Missing, Spec v2.17): no readable website"})
        res = self.build(run_block("2.15"), rws)
        self.assertEqual(res["rejected"], [])

    def test_no_website_missing_without_source_accepted(self):
        rws = rows(7, 27, 17)
        rws[0].update({"Item result": "Missing", "Source URL": "", "Evidence note": "Fee not published."})
        res = self.build(run_block("2.15", no_readable_website=True, access_reason="NO-WEBSITE"), rws)
        self.assertEqual(res["rejected"], [])

    def test_read_missing_without_source_still_rejected(self):
        rws = rows(7, 27, 17)
        rws[0].update({"Item result": "Missing", "Source URL": "", "Evidence note": "Fee not published."})
        res = self.build(run_block("2.15"), rws)
        self.assertIn("Missing with no source URL", "; ".join(res["rejected"][0]["problems"]))

    def test_vocabulary_still_enforced(self):
        rws = rows(7, 27, 14)
        rws[0]["Item result"] = "Fail"
        res = self.build(run_block(), rws)
        self.assertEqual(len(res["rejected"]), 1)


if __name__ == "__main__":
    unittest.main()
