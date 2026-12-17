"""Spec v2.28 s.4.2 / s.4.2.1: emails from mailto links and structured data,
the four do-not-harvest notice types, and the delivery route."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import run_audit  # noqa: E402

FIRM = {"firm_id": "example-air", "name": "Example Air"}


def _pages(home_html="", home_text="", contact_html="", contact_text="",
           privacy_text="", terms_text=""):
    return {"home_html": home_html, "home_text": home_text, "home_url": "https://example.com/",
            "contact_html": contact_html, "contact_text": contact_text,
            "contact_url": "https://example.com/contact" if (contact_html or contact_text) else None,
            "privacy_text": privacy_text, "privacy_url": "https://example.com/privacy" if privacy_text else None,
            "terms_text": terms_text, "terms_url": None}


def test_mailto_link_without_address_in_text():
    html = '<a href="mailto:Service@ExampleAir.com?subject=Hi">Email us</a>'
    d = run_audit.check_delivery(_pages(home_html=html, home_text="Email us"), FIRM, "2026-12-17")
    assert d["primary_email"] == "service@exampleair.com"
    assert d["email_sources"][0]["source_type"] == "website click-to-email link"
    assert d["delivery_route"] == "advertising email allowed"
    assert d["can_spam_requirements_met"] == "Yes" and "PO Box 1622" in d["can_spam_note"]


def test_structured_data_email():
    html = ('<script type="application/ld+json">{"@type":"HVACBusiness","name":"Example Air",'
            '"email":"mailto:office@exampleair.com"}</script>')
    d = run_audit.check_delivery(_pages(home_html=html, home_text="Example Air"), FIRM, "2026-12-17")
    assert d["emails_found"] == ["office@exampleair.com"]
    assert d["email_sources"][0]["source_type"] == "website structured data"


def test_contact_page_first_and_sources_kept():
    d = run_audit.check_delivery(_pages(home_text="info@exampleair.com",
                                        contact_text="Write to sales@exampleair.com"),
                                 FIRM, "2026-12-17")
    assert d["primary_email"] == "sales@exampleair.com"
    assert [x["source_type"] for x in d["email_sources"]] == ["website contact page", "website footer"]


def test_privacy_only_notice_does_not_bar():
    d = run_audit.check_delivery(_pages(home_text="info@exampleair.com Privacy Do Not Sell or Share My "
                                                  "Personal Information"), FIRM, "2026-12-17")
    assert d["notice_type"] == "privacy-only"
    assert d["delivery_route"] == "advertising email allowed"


def test_sms_consent_notice_is_privacy_only():
    d = run_audit.check_delivery(_pages(home_text="info@exampleair.com. We do not sell or share your SMS "
                                                  "consent or mobile information with third parties."),
                                 FIRM, "2026-12-17")
    assert d["notice_type"] == "privacy-only"


def test_address_notice_bars_marketing():
    d = run_audit.check_delivery(_pages(home_text="info@exampleair.com",
                                        privacy_text="We will not sell or share your email address "
                                                     "with anyone."), FIRM, "2026-12-17")
    assert d["notice_type"] == "address-notice"
    assert d["delivery_route"] == "website verification only"
    # an address notice bars sending, not collection: the run record keeps the address
    assert run_audit._run_record_primary_email(d)[0] == "info@exampleair.com"


def test_prohibiting_term_wins():
    d = run_audit.check_delivery(_pages(home_text="info@exampleair.com. Do not harvest addresses from this "
                                                  "site. We will not share your email address."),
                                 FIRM, "2026-12-17")
    assert d["notice_type"] == "prohibiting"
    assert d["delivery_route"] == "website verification only"


def test_multiple_emails_no_single_primary():
    d = run_audit.check_delivery(_pages(contact_text="a@exampleair.com or b@exampleair.com"),
                                 FIRM, "2026-12-17")
    assert d["primary_email"] == "Multiple"
    assert d["delivery_route"] == "website verification only"
