"""Spec v2.32 (Tim 2026-12-20): phones per source and the 'listings disagree' flag (load_phones)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "orchestrator"))

import load_phones as LP  # noqa: E402


def test_air_star_now_listings_disagree():
    rec = {"firm_id": "air-star-now", "website_readable": False, "website": [], "google": "7135974457",
           "meta": "7139299595", "yelp": None, "checked_on": "2026-12-21"}
    assert LP.phone_check(rec).startswith("listings disagree")
    assert ("7135974457", "Google listing") in LP.phone_rows(rec)
    assert ("7139299595", "Meta place") in LP.phone_rows(rec)


def test_readable_site_or_agreeing_listings_clear_the_flag():
    base = {"firm_id": "x", "google": "7135974457", "meta": "7139299595", "checked_on": "2026-12-21"}
    assert LP.phone_check(dict(base, website_readable=True)) is None
    assert LP.phone_check(dict(base, website_readable=False, meta="7135974457")) is None
    assert LP.phone_check(dict(base, website_readable=False, meta=None)) is None


def test_website_phones_and_bad_values():
    rec = {"website": ["7135550100", "7135550101"], "google": "12", "meta": None, "yelp": "8325550100"}
    rows = LP.phone_rows(rec)
    assert ("7135550100", "website") in rows and ("8325550100", "Yelp listing") in rows
    assert all(p != "12" for p, _ in rows)
