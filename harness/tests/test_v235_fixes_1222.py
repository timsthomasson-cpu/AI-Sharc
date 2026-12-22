"""Spec v2.35 amendment (Tim 2026-12-22): expired-domain pages are PARKED; initials are not a website name;
a title segment holding the firm's name is the name."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run_audit as RA  # noqa: E402

NAMECHEAP = ("Domain registration has expired. If you own this domain, you may still be able to renew it "
             "through your Namecheap account. To renew: sign in, open Domain List, select this domain, and "
             "choose Renew. Discover domains on auction now. " + "Take auctions with you wherever you go. " * 60)


def test_expired_domain_page_is_parked_whatever_its_length():
    assert len(NAMECHEAP) > 1500
    assert RA.is_parked_page(NAMECHEAP, "https://houstonhvacpros.co/")


def test_firm_site_mentioning_renewal_is_not_parked():
    text = ("Smith Air Conditioning. Renew your maintenance plan every spring. Our warranty has expired? "
            "Call us. " * 40)
    assert not RA.is_parked_page(text, "https://smithair.com/")


def test_initials_are_not_a_business_name():
    assert RA.is_placeholder_name("JM")
    assert RA.is_placeholder_name("A.B.")
    assert not RA.is_placeholder_name("John Moore Services")
    assert not RA.is_placeholder_name("Abacus")


def test_logo_initials_skipped_for_title_with_firm_name():
    html = ('<html><head><title>Seabrook AC Repair | John Moore Services</title></head><body>'
            '<header><img class="logo" src="l.png" alt="JM logo"></header><p>Call today.</p></body></html>')
    name, method = RA.site_name_from_html(html, "https://www.johnmooreservices.com/service-area/seabrook-ac-repair/",
                                          "John Moore Services")
    assert name == "John Moore Services", (name, method)
