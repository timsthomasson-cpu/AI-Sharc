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


def test_cloudflare_error_page_is_a_failed_read_not_a_name():
    from aisharc_harness.evidence import fetchers as F
    html = "<html><head><title>Cloudflare 5XX Level Error</title></head><body>Error 522</body></html>"
    assert F.is_challenge_page(html)
    assert RA.is_placeholder_name("Cloudflare 5XX Level Error")


def test_core_name_before_suffix_names_the_firm():
    firm = {"name": "Air Quality Express - Duct Cleaning Houston"}
    assert RA.names_firm_core(firm, "Welcome to Air Quality Express. Call (832) 781-0105.")
    assert not RA.names_firm_core(firm, "Welcome to Quality Duct Pros.")
    assert not RA.names_firm_core({"name": "Acme - Houston"}, "Acme is great")  # one word core is not enough


def test_near_empty_page_uses_second_network_read(monkeypatch):
    from aisharc_harness.evidence import fetchers as F

    class Resp:
        status_code = 200
        url = "https://example-firm.com/"
        text = "<html><body>Loading</body></html>"
    monkeypatch.setattr(F.requests, "get", lambda *a, **k: Resp())
    full = "<html><body>" + "Example Firm air conditioning repair in Houston. " * 60 + "</body></html>"
    monkeypatch.setattr(F, "_second_network",
                        lambda url, failure: F.Evidence("website-pc-playwright", url, "2026-12-22", exact=full,
                                                        accessible=True))
    ev = F.fetch_url("https://example-firm.com/")
    assert ev.accessible and ev.method == "website-pc-playwright"


def test_server_error_is_no_response_without_second_read(monkeypatch):
    from aisharc_harness.evidence import fetchers as F

    class Resp:
        status_code = 522
        url = "https://example-firm.com/"
        text = "error"
    monkeypatch.setattr(F.requests, "get", lambda *a, **k: Resp())
    monkeypatch.setattr(F, "_second_network", lambda url, failure: None)
    ev = F.fetch_url("https://example-firm.com/")
    assert not ev.accessible and ev.reason.startswith("[NO-RESPONSE]")
