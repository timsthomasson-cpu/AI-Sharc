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


def test_name_search_needs_matching_phone(monkeypatch):
    other = dict(BIZ, phone="+17135559999")
    _mock(monkeypatch, {"/businesses/search/phone": (200, {"businesses": []}, ""),
                        "/businesses/search": (200, {"businesses": [other]}, "")})
    r = YA.read_yelp_listing("Example Heating & Air", "Houston", phone="713-555-0100", key=KEY)
    assert r.status == "not_found" and r.calls == 2


def test_name_search_exact_name_without_phone(monkeypatch):
    nophone = dict(BIZ, phone="")
    _mock(monkeypatch, {"/businesses/search": (200, {"businesses": [nophone]}, "")})
    r = YA.read_yelp_listing("Example Heating & Air", "Houston", phone=None, key=KEY)
    assert r.found and r.found_by == "name_search" and r.calls == 1


def test_two_listings_share_phone_goes_to_review(monkeypatch):
    _mock(monkeypatch, {"/businesses/search/phone": (200, {"businesses": [BIZ, dict(BIZ, id="x2")]}, "")})
    r = YA.read_yelp_listing("Example", "Houston", phone="7135550100", key=KEY)
    assert r.status == "review" and r.candidates == 2


def test_http_error_reason_has_no_key(monkeypatch):
    _mock(monkeypatch, {"/businesses/search/phone": (401, {"error": {"code": "TOKEN_INVALID"}}, "")})
    r = YA.read_yelp_listing("Example", "Houston", phone="7135550100", key=KEY)
    assert r.status == "not_checked"
    assert "401" in r.reason and "TOKEN_INVALID" in r.reason and KEY not in r.reason
