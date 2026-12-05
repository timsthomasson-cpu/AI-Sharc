"""Meta places read from the weekly sweep when the places tool is not on the server (Tim, 2026-12-03)."""
import run_audit

REC = {"sweep_id": "meta-places__houston-77002__20261203T171117-0600", "place_id": "386820130935077",
       "name": "Cool Care Heating and Air Conditioning", "phone": "+1 713-979-5132", "street": None,
       "city": "Houston", "state": "TX", "zip": "77080",
       "categories": ["Heating, Ventilating & Air Conditioning Service", "Contractor"],
       "average_rating": 5.0, "number_of_ratings": 14, "number_of_local_ratings": 122,
       "website": "https://www.coolcareac.com/", "permanently_closed": False, "temporarily_closed": False,
       "read_at": "2026-12-03T17:15:34-06:00"}


def test_sweep_used_without_places_tool(monkeypatch):
    monkeypatch.setattr(run_audit, "PLACES_CLI", "/nonexistent/places")
    notes = []
    listing = run_audit.fetch_listing("386820130935077", notes, REC)
    assert listing["place_id"] == "386820130935077"
    assert listing["rating"] == 5.0 and listing["rating_count"] == 14
    assert listing["phone"] == "+1 713-979-5132"
    assert "Heating, Ventilating & Air Conditioning Service" in listing["categories"]
    assert "sweep" in listing["source"]


def test_not_in_sweep_is_not_read(monkeypatch):
    monkeypatch.setattr(run_audit, "PLACES_CLI", "/nonexistent/places")
    notes = []
    assert run_audit.fetch_listing("123", notes, None) is None
    assert "latest Meta place sweep" in notes[0]
    assert run_audit.fetch_listing(None, [], None) is None


def test_bad_href_does_not_raise():
    # 4 Dec: "//[request-service-menu-url]" on a firm's site stopped a batch.
    assert run_audit._safe_urljoin("https://example.com/", "//[request-service-menu-url]") == ""
    assert run_audit._safe_urljoin("https://example.com/", "/services") == "https://example.com/services"
    html = '<a href="//[request-service-menu-url]">AC repair service</a>'
    run_audit.find_service_page(html, "https://example.com/")


def test_website_without_scheme_gets_https():
    # 4 Dec: 76 firm records had no scheme; those firms were not read (Tim: add https:// in the audit).
    assert run_audit.with_scheme("schaffermech.com") == "https://schaffermech.com"
    assert run_audit.with_scheme(" www.example.com/ ") == "https://www.example.com/"
    assert run_audit.with_scheme("http://example.com") == "http://example.com"
    assert run_audit.with_scheme("HTTPS://example.com") == "HTTPS://example.com"
    assert run_audit.with_scheme(None) is None
