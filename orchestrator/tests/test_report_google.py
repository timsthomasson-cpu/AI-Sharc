import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "harness"))

import report_google as RG  # noqa: E402


def test_place_id_from_record_or_evidence():
    assert RG.place_id_for("ChIJabc", "x") == "ChIJabc"
    ev = "Carried over: Google Business Profile listing, place ID ChIJdfmiteHQQIYRKwSRVsFsZCQ (https://...)"
    assert RG.place_id_for(None, ev) == "ChIJdfmiteHQQIYRKwSRVsFsZCQ"
    assert RG.place_id_for(None, "no id here") is None


def test_pick_firms_filters():
    rows = [("a", "ChIJ1", None), ("b", None, "place ID ChIJ2 ("), ("c", None, "none")]
    assert RG.pick_firms(rows) == {"a": "ChIJ1", "b": "ChIJ2"}
    assert RG.pick_firms(rows, {"b"}) == {"b": "ChIJ2"}


def test_read_rating_uses_minimal_field_mask():
    seen = {}

    def fake(method, url, headers, body=None):
        seen["mask"] = headers["X-Goog-FieldMask"]
        seen["url"] = url
        return 200, {"id": "ChIJ1", "rating": 4.8, "userRatingCount": 312}, ""

    ok, rating, count, reason = RG.read_rating("ChIJ1", "k", fake)
    assert ok and rating == 4.8 and count == 312 and reason == ""
    assert seen["mask"] == "id,rating,userRatingCount"
    assert seen["url"].endswith("/ChIJ1")


def test_read_rating_error():
    ok, *_rest, reason = RG.read_rating("ChIJ1", "k", lambda *a, **k: (400, {}, ""))
    assert not ok and "HTTP 400" in reason
