"""Yelp read through Playwright where the browser-service CLI is unavailable
(Spec v2.14 s.4 data sources, s.14 guardrails): the rendered page is parsed,
the name check on candidates is kept, and a block or CAPTCHA stops the read
(Not accessible) with no retry. Playwright is mocked; no live call."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aisharc_harness.evidence import fetchers as F  # noqa: E402
from aisharc_harness.evidence import google_yelp as GY  # noqa: E402

URL_A = "https://www.yelp.com/biz/example-heating-and-air-coppell"
URL_B = "https://www.yelp.com/biz/example-heating-and-air-austin"


def _page(name, phone="(555) 555-0100", rating="4.5", count="88", category="Heating & Air Conditioning/HVAC"):
    return """<html><head><title>%s - Updated November 2026 - 12 Photos &amp; %s Reviews -
12 Main St, Coppell, Texas - %s - Phone Number - Yelp</title>
<script type="application/ld+json">{"@context": "https://schema.org", "@type": "LocalBusiness",
"name": "%s", "telephone": "%s", "address": {"streetAddress": "12 Main St",
"addressLocality": "Coppell", "addressRegion": "TX", "postalCode": "75019"},
"aggregateRating": {"ratingValue": %s, "reviewCount": %s}}</script></head>
<body><h1>%s</h1><p>Specialties We install, repair and replace AC systems. Established in 2009.</p>
</body></html>""" % (name, count, category, name, phone, rating, count, name)


CAPTCHA = """<html><head><title>yelp.com</title>
<script src="https://geo.captcha-delivery.com/captcha/"></script></head>
<body>Please verify you are a human.</body></html>"""


def _setup(monkeypatch, pages, loads=None):
    monkeypatch.setattr(GY, "browser_service_available", lambda: False)
    monkeypatch.setattr(F, "polite_sleep", lambda: None)

    def get(url):
        if loads is not None:
            loads.append(url)
        return pages[url]
    monkeypatch.setattr(GY, "_playwright_get", get)


def test_parse_rendered_yelp_page():
    p = GY.parse_yelp_html(_page("Example Heating &amp; Air"), URL_A)
    assert p["accessible"] and p["name"] == "Example Heating & Air"
    assert (p["rating"], p["count"], p["phone"]) == (4.5, 88, "(555) 555-0100")
    assert p["city"] == "Coppell" and p["categories"] == ["Heating & Air Conditioning/HVAC"]
    assert p["has_install"] and p["has_repair"] and p["founding_year_field"] == 2009


def test_playwright_read_used_when_cli_unavailable_with_name_check(monkeypatch):
    loads = []
    _setup(monkeypatch, {URL_B: (200, _page("Airtron Austin"), ""),
                         URL_A: (200, _page("Airtron Heating & Air Conditioning"), "")}, loads)
    monkeypatch.setattr(GY, "search_yelp_urls", lambda n, t: (True, [URL_B, URL_A]))
    y = GY.fetch_yelp("Airtron Heating & Air Conditioning", None)
    # The other location fails the name check; the firm's page is used.
    assert y["accessible"] and y["url"] == URL_A and y["platform_status"] == "found"
    assert y["method"] == "playwright-rendered"
    assert loads == [URL_B, URL_A]


def test_block_or_captcha_stops_the_read(monkeypatch):
    loads = []
    _setup(monkeypatch, {URL_A: (200, CAPTCHA, ""), URL_B: (200, _page("Example"), "")}, loads)
    monkeypatch.setattr(GY, "search_yelp_urls", lambda n, t: (True, [URL_A, URL_B]))
    y = GY.fetch_yelp("Example", None)
    assert not y["accessible"] and y["platform_status"] == "not_checked"
    assert "not worked around" in y["reason"]
    assert loads == [URL_A]                      # no retry, no other candidate

    loads.clear()
    _setup(monkeypatch, {URL_A: (403, "<html>Forbidden</html>", "")}, loads)
    y = GY.fetch_yelp("Example", URL_A)
    assert y["platform_status"] == "not_checked" and "HTTP 403" in y["reason"]


def test_render_failure_is_not_checked_not_absent(monkeypatch):
    _setup(monkeypatch, {URL_A: (None, "", "rendered read failed: timeout")})
    monkeypatch.setattr(GY, "search_yelp_urls", lambda n, t: (True, [URL_A]))
    y = GY.fetch_yelp("Example", None)
    assert not y["accessible"] and y["platform_status"] == "not_checked"


def test_browser_service_preferred_when_available(monkeypatch):
    monkeypatch.setattr(GY, "browser_service_available", lambda: True)
    monkeypatch.setattr(GY, "browser_open", lambda url: "## Information about Example\nPhone: (555) 555-0100\n"
                        "Rating: 4.0 stars\nBased on 12 reviews\n")
    page = GY.read_yelp_page(URL_A)          # conftest makes any Playwright call fail
    assert page["method"] == "browser-service" and page["parsed"]["count"] == 12
