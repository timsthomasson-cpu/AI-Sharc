"""Spec v2.27 (Tim, 2026-12-16): website name and phone reading, PARKED
redirects, and the firm-side listing results (no review queue)."""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import run_audit as RA  # noqa: E402
from aisharc_harness.rules import engine as E  # noqa: E402


def test_bad_names_are_skipped():
    assert RA.is_placeholder_name("EARTHAIRCONDITIONING.COM")
    assert RA.is_placeholder_name("Houston A 3")
    assert RA.is_placeholder_name("Air Duct Cleaning")
    assert not RA.is_placeholder_name("Geothermal Xperts")
    assert not RA.is_placeholder_name("Houston Air Pros")
    assert not RA.is_placeholder_name("A1 Plus Heating")


def test_name_order_skips_domain_and_uses_logo_or_title_tail():
    html = ('<html><head><meta property="og:site_name" content="EARTHAIRCONDITIONING.COM">'
            '<title>AC Repair Houston | Geothermal Xperts</title></head>'
            '<body><img src="/logo.png" alt="Geothermal Xperts logo"><p>text</p></body></html>')
    name, how = RA.site_name_from_html(html, "https://x.test", "Some Other Name")
    assert name == "Geothermal Xperts" and how == "header logo alt text"
    html2 = '<html><head><title>AC Repair Houston | Geothermal Xperts</title></head><body>x</body></html>'
    name, how = RA.site_name_from_html(html2, "https://x.test", "Zzz")
    assert name == "Geothermal Xperts" and "last segment" in how


def test_tel_links_and_repeated_digits():
    assert RA.tel_link_phones('<a href="tel:+1-713-555-0100">Call</a>') == ["+1-713-555-0100"]
    assert E.norm_phone("000-000-0000") is None
    assert E.norm_phone("713-555-0100") == "7135550100"


def test_parking_host_redirect_is_parked():
    long_text = "x" * 5000
    assert RA.is_parked_page(long_text, "https://forsale.godaddy.com/forsale/ajheatingandcooling.com?x=1")
    assert RA.is_parked_page("", "https://www.hugedomains.com/domain_profile.cfm?d=x")
    assert not RA.is_parked_page(long_text, "https://www.ajheating.com/")


def test_engine_website_no_phone_is_firm_side():
    ev = {"status": "found", "listing": {"place_id": "P", "url": "u"},
          "name_match": True, "phone_match": False, "category_match": True,
          "website_no_phone": True, "mismatch": "the website shows no phone number"}
    row = E.check_listing_item("G6.3", ev, E.Definitions())
    assert row.result == E.MISSING and row.gap_side == "firm" and row.gap_reason == "WEBSITE-NO-PHONE"


def test_engine_no_google_match_is_firm_side():
    ev = {"status": "absent", "search": "s", "reason": "NO-GOOGLE-MATCH: no listing (no match)"}
    row = E.check_listing_item("G6.1", ev, E.Definitions())
    assert row.result == E.MISSING and row.gap_reason == "NO-GOOGLE-MATCH" and row.gap_side == "firm"


def test_engine_google_phone_differs_and_duplicates():
    ev = {"status": "found", "listing": {"place_id": "P", "url": "u"},
          "name_match": True, "phone_match": False, "category_match": True,
          "phone_differs": True, "website_match": False, "duplicates": ["m2"]}
    row = E.check_listing_item("G6.1", ev, E.Definitions())
    assert row.gap_reason == "GOOGLE-PHONE-DIFFERS" and "merge or remove" in row.evidence


class _Ev:
    def __init__(self, url):
        self.source_url = url
        self.accessible = True
        self.reason = ""


def test_redirect_to_unrelated_site_is_wrong_content():
    pages = {"home_fetch": {"initial_html": _Ev("https://www.zaful.com/?lkid=1")},
             "home_text": "Women and Men's Fashion Clothing sale"}
    firm = {"name": "Brush Mechanical", "phone_recorded": "+1 713-937-9027"}
    assert RA.left_for_other_site(pages, "http://brushmechanical.com/", firm) == "WRONG-CONTENT"
    pages["home_fetch"]["initial_html"] = _Ev("https://forsale.godaddy.com/forsale/x.com")
    assert RA.left_for_other_site(pages, "http://x.com/", firm) == "PARKED"


def test_rebrand_redirect_naming_the_firm_is_fine():
    pages = {"home_fetch": {"initial_html": _Ev("https://newbrand.com/")},
             "home_text": "Brush Mechanical is now New Brand. Call 713-937-9027"}
    firm = {"name": "Brush Mechanical", "phone_recorded": "+1 713-937-9027"}
    assert RA.left_for_other_site(pages, "http://brushmechanical.com/", firm) == ""
    pages["home_fetch"]["initial_html"] = _Ev("https://www.brushmechanical.com/home")
    assert RA.left_for_other_site(pages, "http://brushmechanical.com/", firm) == ""


def test_placeholder_and_near_empty_pages():
    firm = {"name": "Action AC LLC", "phone_recorded": "+12814585700"}
    p = {"home_text": "Site not found This site is not published or does not have a domain assigned to it.",
         "home_html": "<title>SITE NOT FOUND</title>"}
    assert RA.placeholder_or_empty(p, firm) == "SUSPENDED"
    p = {"home_text": "Index of / Name Last modified Size Description 400.shtml", "home_html": "<title>Index of /</title>"}
    assert RA.placeholder_or_empty(p, firm) == "SUSPENDED"
    p = {"home_text": "Do Not Sell or Share My Personal Information", "home_html": "<title></title>"}
    assert RA.placeholder_or_empty(p, firm) == "PARKED"
    p = {"home_text": "Loading...", "home_html": ""}
    assert RA.placeholder_or_empty(p, firm) == "WRONG-CONTENT"
    p = {"home_text": "Action AC LLC - call 281-458-5700", "home_html": ""}
    assert RA.placeholder_or_empty(p, firm) == ""
    p = {"home_text": "x" * 2000, "home_html": "<title>Real Firm</title>"}
    assert RA.placeholder_or_empty(p, firm) == ""
