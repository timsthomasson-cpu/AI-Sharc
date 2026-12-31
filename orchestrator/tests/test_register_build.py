import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "harness"))

import firm_area as FA  # noqa: E402
import register_build as RB  # noqa: E402

AREA = FA.Area({"75024", "75093"})


def place(pid, name, addr):
    return {"id": pid, "displayName": {"text": name}, "formattedAddress": addr}


def test_search_names_dba():
    assert RB.search_names("LONE STAR COMFORTAIRE INC DBA AIR FLO") == ["LONE STAR COMFORTAIRE INC DBA AIR FLO", "AIR FLO"]
    assert RB.search_names("PLANO MAINTENANCE") == ["PLANO MAINTENANCE"]


def test_tidy_and_slug():
    assert RB.tidy("HESSE AIR CONDITIONING AND HEATING") == "Hesse Air Conditioning And Heating"
    assert RB.slug("Lexany's Heating & AC") == "lexanys-heating-and-ac"


def test_classify_accepts_one_listing_in_area():
    ps = [place("p1", "Plano Maintenance", "123 Main St, Plano, TX 75024, USA"),
          place("p2", "Plano Maintenance", "9 Elm St, Austin, TX 78701, USA")]
    out, p = RB.classify(["PLANO MAINTENANCE"], ps, AREA)
    assert out == "accepted" and p["id"] == "p1"


def test_classify_several_and_none():
    ps = [place("p1", "Paradise Air Inc", "1 A St, Plano, TX 75024"), place("p2", "Paradise Air Inc", "2 B St, Plano, TX 75093")]
    assert RB.classify(["PARADISE AIR INC"], ps, AREA)[0] == "several matches"
    assert RB.classify(["SOMETHING ELSE LLC"], ps, AREA)[0] == "no match"


def test_text_search_uses_pro_field_mask():
    seen = {}

    def fake(method, url, headers, body=None):
        seen["mask"] = headers["X-Goog-FieldMask"]
        return 200, {"places": []}, ""

    ok, places, _ = RB.text_search("x", "k", fake)
    assert ok and places == []
    assert "rating" not in seen["mask"] and "userRatingCount" not in seen["mask"]


def test_town_only_address_counts_when_town_in_area():
    import firm_area as FA
    pl = RB.Place(FA.Area({"75024"}), {"plano", "frisco"})
    assert pl.has_address("Plano, TX, USA")
    assert pl.has_address("123 Main St, Plano, TX 75024, USA")
    assert not pl.has_address("Austin, TX, USA")
    assert not pl.has_address("123 Main St, Austin, TX 78701, USA")
    assert not pl.has_address(None)
