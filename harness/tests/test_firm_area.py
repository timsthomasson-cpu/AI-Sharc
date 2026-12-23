"""The firm's own area replaces the Houston-only rules (Tim 2026-12-23, "fix Houston only rules")."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "orchestrator"))

import firm_area as FA  # noqa: E402
import firm_lookup as FL  # noqa: E402
import run_audit as RA  # noqa: E402
import website_search as W  # noqa: E402
import website_search_ai as AI  # noqa: E402
import website_search_google as G  # noqa: E402
from aisharc_harness.rules import directories as D  # noqa: E402

TABLE = {"77002": (29.76, -95.36, "Houston"), "77449": (29.84, -95.73, "Katy"), "77833": (30.17, -96.40, "Brenham"),
         "78230": (29.54, -98.55, "San Antonio"), "78130": (29.70, -98.12, "New Braunfels"),
         "78701": (30.27, -97.74, "Austin"), "75024": (33.08, -96.80, "Plano"), "75201": (32.79, -96.80, "Dallas"),
         "75961": (31.60, -94.65, "Nacogdoches"), "75701": (32.32, -95.30, "Tyler")}


def area(*zips, town=None):
    return FA.build(TABLE, zips, town)


SA = {"firm_id": "x", "name": "Alamo Breeze Air", "town": "San Antonio", "phones": ["2105550101"], "address": None,
      "area": area("78230")}


def page(**kw):
    return dict({"url": "https://a.com/", "final_url": "https://a.com/", "readable": True, "parked": False, "html": "",
                 "text": "", "site_name": None, "phones": []}, **kw)


def test_each_area_is_near_and_not_the_next_metro():
    assert area("78230").has("78130") and not area("78230").has("78701") and not area("78230").has("77002")
    assert area("75024").has("75201") and not area("75024").has("75961")
    assert not area("75961").has("75701") and not area("77833").has("77002")


def test_houston_firm_keeps_770_to_775():
    a = area("77002")
    assert a.has("77449") and a.has("77210") and not a.has("77833") and not a.has("78230")   # 77210: PO box ZIP


def test_town_alone_and_no_place():
    assert area(town="San Antonio").has("78130")
    assert area() is None and FA.of({}) is FA.HOUSTON_AREA


def test_street_number_is_not_the_zip():
    assert not area("78230").has_address("78230 Main St, Dallas, TX 75201")


def test_lookup_accepts_the_firms_own_area_only():
    here = {"id": "p1", "displayName": {"text": "Alamo Breeze Air"}, "formattedAddress": "1 A St, San Antonio, TX 78230"}
    there = dict(here, id="p2", formattedAddress="1 A St, Houston, TX 77002")
    assert FL.classify(SA, [here, there]) == ("accepted", here)
    assert FL.classify(SA, [there])[0] == "no match"


def test_google_listing_and_website_by_name():
    p = {"id": "p1", "displayName": {"text": "Alamo Breeze Air"}, "formattedAddress": "1 A St, San Antonio, TX 78230"}
    assert G.place_is_firm(SA, p) == "name and address in its area"
    assert G.place_is_firm(SA, dict(p, formattedAddress="1 A St, Houston, TX 77002")) is None
    assert W.judge(SA, page(site_name="Alamo Breeze Air", text="Serving 78130"))[1] == "name and area"
    assert not W.judge(SA, page(site_name="Alamo Breeze Air", text="Serving 77002"))[0]


def test_two_word_town_is_not_the_firms_name():
    firm = dict(SA, name="San Antonio AC Repair")
    assert not W.judge(firm, page(site_name="Smith Air", phones=["(210) 555-0101"], text="AC in San Antonio"))[0]
    assert W.judge(firm, page(site_name="x", phones=["(210) 555-0101"], text="San Antonio AC Repair"))[0]
    assert not FL.name_matches("San Antonio AC", "Smith San Antonio AC Repair")
    assert D.is_generic_name("AC Repair San Antonio") and not D.is_generic_name("Alamo Breeze Air")


def test_page_title_with_a_place_is_not_a_business_name():
    html = "<title>AC Repair San Antonio | Alamo Breeze</title>"
    assert RA.site_name_from_html(html, "https://a.com/", "Other Name")[0] == "Alamo Breeze"
    own = "<title>Home</title><body>Brenham Heating and Air Conditioning, since 1980</body>"
    assert RA.site_name_from_html(own, "https://b.com/", "Brenham Heating and Air Conditioning")[0] == \
        "Brenham Heating and Air Conditioning"


def test_openai_search_gets_the_firms_town(monkeypatch):
    import openai_shopping_query as OQ
    sent = {}

    def fake(cfg, model, text, history, prev, location):
        sent["loc"] = location
        return {}, location, False
    monkeypatch.setattr(OQ, "ask", fake)
    monkeypatch.setattr(OQ, "text_and_citations", lambda r: ("NONE", []))
    AI.search_firm_ai(SA, AI.make_ask("m")[0])
    assert sent["loc"] == {"type": "approximate", "country": "US", "region": "Texas", "city": "San Antonio"}


class Cur:
    """Answers attach()'s three queries for a record with no place that a Plano query named."""
    def __init__(self):
        self.q = ""

    def execute(self, q, args=None):
        self.q = q

    def fetchall(self):
        return [(z, *v) for z, v in TABLE.items()] if "tx_zips" in self.q else [("n", None, None, None, None)]

    def fetchone(self):
        return ("Plano, TX 75024",)


def test_record_with_no_place_takes_the_query_that_named_it():
    f = FA.attach(Cur(), [{"firm_id": "n", "town": "Houston"}])[0]
    assert f["town"] == "Plano" and f["area"].has("75201") and not f["area"].has("77002")
