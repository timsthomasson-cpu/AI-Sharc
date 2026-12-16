"""Yelp Places API reader: phone match, name-search fallback, review and
failure paths, and that the key never appears in a reason. Every call is mocked."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aisharc_harness.evidence import yelp_api as YA  # noqa: E402

KEY = "test-yelp-key-not-real"
BIZ = {"id": "abc123", "name": "Example Heating & Air", "phone": "+17135550100",
       "url": "https://www.yelp.com/biz/example-heating-houston?adjust=1",
       "rating": 4.5, "review_count": 87, "categories": [{"title": "Heating & Air Conditioning/HVAC"}],
       "location": {"city": "Houston", "zip_code": "77002"}}


def _mock(monkeypatch, responses):
    calls = []

    def fake(path, params, key):
        calls.append((path, params))
        return responses[path]
    monkeypatch.setattr(YA, "_request", fake)
    return calls


def test_no_key(monkeypatch):
    monkeypatch.delenv(YA.API_KEY_ENV, raising=False)
    r = YA.read_yelp_listing("Example", "Houston", phone="713-555-0100")
    assert r.status == "not_checked" and r.calls == 0


def test_found_by_phone(monkeypatch):
    calls = _mock(monkeypatch, {"/businesses/search/phone": (200, {"businesses": [BIZ]}, "")})
    r = YA.read_yelp_listing("Example Heating", "Houston", phone="(713) 555-0100", key=KEY)
    assert r.found and r.found_by == "phone" and r.calls == 1
    assert calls[0][1] == {"phone": "+17135550100"}
    assert r.url == "https://www.yelp.com/biz/example-heating-houston"
    assert r.facts["review_count"] == 87
    assert set(r.stored()) == {"status", "found_by", "yelp_business_id", "yelp_url", "reason", "checked_at"}


def test_name_search_other_phone_same_name_and_city(monkeypatch):
    # v2.26: a close name in the firm's town with another phone is the firm's
    # listing, flagged phone_differs (G6.3 fails firm side).
    other = dict(BIZ, phone="+17135559999")
    _mock(monkeypatch, {"/businesses/search/phone": (200, {"businesses": []}, ""),
                        "/businesses/search": (200, {"businesses": [other]}, "")})
    r = YA.read_yelp_listing("Example Heating & Air", "Houston", phone="713-555-0100", key=KEY)
    assert r.found and r.found_by == "name_address" and r.phone_differs and r.calls == 2


def test_name_search_exact_name_without_phone(monkeypatch):
    nophone = dict(BIZ, phone="")
    _mock(monkeypatch, {"/businesses/search": (200, {"businesses": [nophone]}, "")})
    r = YA.read_yelp_listing("Example Heating & Air", "Houston", phone=None, key=KEY)
    assert r.found and r.found_by == "name_address" and not r.phone_differs and r.calls == 1


def test_two_listings_share_phone_settled_by_name(monkeypatch):
    other = dict(BIZ, id="x2", name="Someone Else HVAC")
    _mock(monkeypatch, {"/businesses/search/phone": (200, {"businesses": [other, BIZ]}, "")})
    r = YA.read_yelp_listing("Example Heating & Air", "Houston", phone="7135550100", key=KEY)
    assert r.found and r.business_id == "abc123" and r.settled_by == "name" and r.candidates == 2


def test_duplicates_settled_by_most_reviews(monkeypatch):
    dup = dict(BIZ, id="x2", review_count=3, url="https://www.yelp.com/biz/example-2")
    _mock(monkeypatch, {"/businesses/search/phone": (200, {"businesses": [dup, BIZ]}, "")})
    r = YA.read_yelp_listing("Example Heating & Air", "Houston", phone="7135550100", key=KEY)
    assert r.found and r.business_id == "abc123" and r.settled_by == "duplicates"
    assert r.others == ["https://www.yelp.com/biz/example-2"]


def test_closed_listing_dropped(monkeypatch):
    closed = dict(BIZ, id="old", is_closed=True)
    _mock(monkeypatch, {"/businesses/search/phone": (200, {"businesses": [closed, BIZ]}, "")})
    r = YA.read_yelp_listing("Whatever", "Houston", phone="7135550100", key=KEY)
    assert r.found and r.business_id == "abc123" and r.settled_by == "single"


def test_phone_differs_found_by_name_and_address(monkeypatch):
    other = dict(BIZ, phone="+17135559999", name="Example Heating and Air Houston",
                 location={"address1": "4719 Strack Road", "city": "Houston", "zip_code": "77069"})
    _mock(monkeypatch, {"/businesses/search/phone": (200, {"businesses": []}, ""),
                        "/businesses/search": (200, {"businesses": [other]}, "")})
    r = YA.read_yelp_listing("Example Heating & Air, LLC", "Houston", phone="713-555-0100", key=KEY,
                             address="4719 Strack Rd Suite E, Houston, TX")
    assert r.found and r.found_by == "name_address" and r.phone_differs


def test_phone_differs_wrong_address_not_found(monkeypatch):
    other = dict(BIZ, phone="+17135559999",
                 location={"address1": "100 Main St", "city": "Dallas", "zip_code": "75201"})
    _mock(monkeypatch, {"/businesses/search/phone": (200, {"businesses": []}, ""),
                        "/businesses/search": (200, {"businesses": [other]}, "")})
    r = YA.read_yelp_listing("Example Heating & Air", "Houston", phone="713-555-0100", key=KEY,
                             address="4719 Strack Rd, Houston, TX")
    assert r.status == "not_found"


def test_name_close_rules():
    assert YA.name_close("Old Glory Mechanical", "Old Glory Mechanical, LLC")
    assert YA.name_close("Service Squad Houston", "Service Squad")
    assert YA.name_close("Take Air Duct & Carpet Cleaning Specialists", "Take Air Duct & Carpet Specialists, LLC")
    assert not YA.name_close("Ozark Air", "Ozark Services")
    assert YA.name_close("Ozark Air", "Ozark Services", aliases=["Ozark Air"])


def test_failed_call_retried_once_then_api_failed(monkeypatch):
    seen = []
    def fake(path, params, key):
        seen.append(path)
        return 503, None, ""
    monkeypatch.setattr(YA, "_request", fake)
    monkeypatch.setattr(YA, "_sleep", lambda s: None)
    r = YA.read_yelp_listing("Example", "Houston", phone="7135550100", key=KEY)
    assert r.status == "not_checked" and r.reason.startswith("YELP-API-FAILED") and len(seen) == 2


def test_http_error_reason_has_no_key(monkeypatch):
    _mock(monkeypatch, {"/businesses/search/phone": (401, {"error": {"code": "TOKEN_INVALID"}}, "")})
    r = YA.read_yelp_listing("Example", "Houston", phone="7135550100", key=KEY)
    assert r.status == "not_checked" and r.calls == 1
    assert "401" in r.reason and "TOKEN_INVALID" in r.reason and KEY not in r.reason


def test_several_listings_city_fallback(monkeypatch):
    # A chain's shared number: the listing in the firm's town wins over a
    # busier listing elsewhere when no street address matches (v2.26 rule 3 ii).
    austin = dict(BIZ, id="aus", review_count=500,
                  location={"address1": "9 Congress Ave", "city": "Austin", "zip_code": "78701"})
    houston = dict(BIZ, id="hou", review_count=20,
                   location={"address1": "1235 N Loop West", "city": "Houston", "zip_code": "77008"})
    _mock(monkeypatch, {"/businesses/search/phone": (200, {"businesses": [austin, houston]}, "")})
    r = YA.read_yelp_listing("Example Heating & Air", "Houston", phone="7135550100", key=KEY,
                             address="1235 N Loop W Ste 517, Houston, TX")
    assert r.found and r.business_id == "hou" and r.settled_by == "address"
