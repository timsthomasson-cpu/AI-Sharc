import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "harness"))

import firm_area as FA  # noqa: E402
import register_build as RB  # noqa: E402

AREA = FA.Area({"75024", "75093"})


def place(pid, name, addr, types=None):
    return {"id": pid, "displayName": {"text": name}, "formattedAddress": addr, "types": types or []}


def test_search_names_dba():
    assert RB.search_names("LONE STAR COMFORTAIRE INC DBA AIR FLO") == ["LONE STAR COMFORTAIRE INC DBA AIR FLO", "AIR FLO"]
    assert RB.search_names("PLANO MAINTENANCE") == ["PLANO MAINTENANCE"]


def test_tidy_and_slug():
    assert RB.tidy("HESSE AIR CONDITIONING AND HEATING") == "Hesse Air Conditioning And Heating"
    assert RB.slug("Lexany's Heating & AC") == "lexanys-heating-and-ac"


def test_classify_accepts_one_listing_in_area():
    ps = [place("p1", "Plano Maintenance", "123 Main St, Plano, TX 75024, USA", ["hvac_contractor"]),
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


def test_trade_check():
    assert RB.trade_ok({"displayName": {"text": "Zen Solutions"}, "types": ["hvac_contractor"]})
    assert RB.trade_ok({"displayName": {"text": "Cool Zone"}, "types": ["point_of_interest"]})
    assert not RB.trade_ok({"displayName": {"text": "Farmers Insurance - Felix Garcia"}, "types": ["insurance_agency"]})
    assert not RB.trade_ok({"displayName": {"text": "PepsiCo"}, "types": ["corporate_office"]})


def test_individual_licence_needs_both_names():
    hvac = {"displayName": {"text": "Chris Jones Heating and Air"}, "types": ["hvac_contractor"]}
    other = {"displayName": {"text": "Jones Air"}, "types": ["hvac_contractor"]}
    assert RB.person_ok("JONES, CHRIS", hvac)
    assert not RB.person_ok("JONES, CHRIS", other)
    assert RB.person_ok("JONES AIR INC", other)


def test_same_firm_at_another_street_address():
    why = "same website; same name (score 1.00), same metro; same phone; different street addresses (cap 40)"
    assert RB.same_firm(why)
    assert RB.same_firm("same website; close name (score 0.96), same metro; different street addresses (cap 40)")
    assert not RB.same_firm("same phone; different street addresses (cap 40)")
    assert not RB.same_firm("same website, but a brand website shared by locations in several metros (counts 0); "
                            "a shared distinctive word (score 0.62)")
    assert not RB.same_firm("close name (score 0.78), same metro (60); same phone; different street addresses (cap 40)")


def test_text_search_mask_stays_in_the_pro_tier():
    for f in ("nationalPhoneNumber", "internationalPhoneNumber", "websiteUri", "rating", "userRatingCount"):
        assert f not in RB.PRO_FIELDS
    assert "places.types" in RB.PRO_FIELDS


def test_not_hvac_listings_with_air_in_the_name():
    assert not RB.trade_ok({"displayName": {"text": "Alaska Air Cargo"}, "types": ["point_of_interest"]})
    assert not RB.trade_ok({"displayName": {"text": "Wilson Air Center"}, "types": ["airport"]})
    assert not RB.trade_ok({"displayName": {"text": "Guzman Air Brake System"}, "types": ["car_repair"]})
    assert RB.trade_ok({"displayName": {"text": "Blue Air Heating"}, "types": ["hvac_contractor", "car_repair"]})


def test_no_county_mode_helpers():
    assert RB.city_of("123 Main St, Austin, TX 78701, USA") == "Austin"
    assert RB.city_of("Lubbock, TX, USA") == "Lubbock"
    assert RB.AnyTexas().has_address("123 Main St, Austin, TX 78701, USA")
    assert not RB.AnyTexas().has_address("1 Elm St, Tulsa, OK 74101, USA")
