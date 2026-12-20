"""Google listing website test (RUN_TASK=website_search_google, Tim 2026-12-20): the listing must be the firm's,
and its Website is accepted only by the website search's own rule."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "orchestrator"))

import website_search_google as G  # noqa: E402

FIRM = {"firm_id": "texas-same-day-ac-and-plumbing", "name": "Texas Same-Day AC & Plumbing", "town": "Houston",
        "phones": ["7138321055"]}
LISTING = {"id": "ChIJx", "displayName": {"text": "Texas Same-Day AC & Plumbing"}, "nationalPhoneNumber": "(713) 832-1055",
           "formattedAddress": "123 Main St, Houston, TX 77002", "websiteUri": "https://samedayac.com/"}


def good_page(url, name):
    return {"url": url, "final_url": url, "readable": True, "parked": False, "text": "Houston TX",
            "site_name": "Texas Same-Day", "phones": ["(713) 832-1055"]}


def test_listing_by_phone_and_website_confirmed():
    res = G.search_firm_google(FIRM, "k", lambda q, k: (True, [LISTING], None), read=good_page)
    assert res["outcome"] == "website found" and res["website"] == "https://samedayac.com/"
    assert res["listing"]["matched_on"] == "phone"


def test_listing_website_not_confirmed():
    bad = lambda url, name: {"url": url, "final_url": url, "readable": True, "parked": False, "text": "",
                             "site_name": "Other Co", "phones": ["8005550100"]}
    res = G.search_firm_google(FIRM, "k", lambda q, k: (True, [LISTING], None), read=bad)
    assert res["outcome"] == "listing website not confirmed" and res["website"] is None


def test_other_firms_listing_ignored():
    other = dict(LISTING, displayName={"text": "Some Plumbing Co"}, nationalPhoneNumber="(713) 555-0100")
    res = G.search_firm_google(FIRM, "k", lambda q, k: (True, [other], None), read=good_page)
    assert res["outcome"] == "no listing found"


def test_directory_website_dropped_and_no_website():
    d = dict(LISTING, websiteUri="https://www.yelp.com/biz/x")
    assert G.search_firm_google(FIRM, "k", lambda q, k: (True, [d], None))["outcome"].startswith("listing website is a directory")
    n = dict(LISTING); n.pop("websiteUri")
    assert G.search_firm_google(FIRM, "k", lambda q, k: (True, [n], None))["outcome"] == "listing has no website"


def test_name_match_needs_houston_area():
    dallas = dict(LISTING, nationalPhoneNumber="(214) 555-0100", formattedAddress="1 Elm St, Dallas, TX 75201")
    assert G.search_firm_google(FIRM, "k", lambda q, k: (True, [dallas], None))["outcome"] == "no listing found"


# --- Spec v2.33: the Google listing website is the first step of the website search ----------------------------

import website_search as W  # noqa: E402
from aisharc_harness.rules import directories as D  # noqa: E402


def test_v233_google_candidate_only_for_unreadable_or_unconfirmed():
    assert W.google_candidate({"outcome": "listing website not confirmed", "listing_website": "https://x.com/",
                               "why": "not readable"})[0] == "https://x.com/"
    assert W.google_candidate({"outcome": "listing website not confirmed", "listing_website": "https://x.com/",
                               "why": "parked or placeholder"}) == (None, None)
    assert W.google_candidate({"outcome": "listing has no website"}) == (None, None)


def test_v233_usmapid_is_a_directory():
    assert D.is_directory_url("https://usmapid.org/details/hvac-repair-champions-ChIJKZN")
    assert D.is_directory_url("https://usmapinformation.com/details/x")


def test_v233_google_step_error_does_not_stop_the_search(monkeypatch):
    import website_search_google as G2
    monkeypatch.setattr(G2, "search_firm_google", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    res = W.google_step(FIRM, "k")
    assert res["outcome"] == "error"
