"""Spec v2.24 s.13: places named on the firm's website (stored, not scored)."""
from aisharc_harness.rules import area_extract as AX


def _names(rec):
    return {p["norm"]: p["how"] for p in rec["sa_places"]}


def test_list_of_places_counts():
    rec = AX.extract([{"url": "https://firm.com/service-area", "role": "area",
                       "text": "Areas we serve\nKaty, Cypress, Sugar Land, Pearland and Spring"}])
    n = _names(rec)
    for p in ("katy", "cypress", "sugar land", "pearland", "spring"):
        assert p in n


def test_person_name_and_lower_case_word_do_not_count():
    rec = AX.extract([{"url": "https://firm.com/", "role": "home",
                       "text": "Our technician Allen fixed the unit. Call for home comfort and energy savings."}])
    assert _names(rec) == {}


def test_service_wording_single_place():
    rec = AX.extract([{"url": "https://firm.com/", "role": "home",
                       "text": "Proudly serving Houston since 1998."}])
    assert _names(rec) == {"houston": "service wording"}


def test_place_with_tx():
    rec = AX.extract([{"url": "https://firm.com/", "role": "home", "text": "Same-day AC repair in Katy, TX."}])
    assert _names(rec)["katy"] == "with TX"


def test_zip_in_phone_address_and_price_not_counted():
    rec = AX.extract([{"url": "https://firm.com/contact", "role": "contact",
                       "text": "Call (713) 770-0201. Visit 1234 Main St, Houston, TX 77002. Tune-up $77049 off."}])
    assert rec["sa_zips_explicit"] == []
    assert rec["address_city"] == "Houston" and rec["address_zip"] == "77002"
    # the address alone does not make Houston a service-area place
    assert "houston" not in _names(rec)


def test_zip_list_counts():
    rec = AX.extract([{"url": "https://firm.com/zips", "role": "area",
                       "text": "ZIP codes we serve: 77002, 77003, 77004, 77005"}])
    assert rec["sa_zips_explicit"] == ["77002", "77003", "77004", "77005"]


def test_region_word_is_not_a_place():
    rec = AX.extract([{"url": "https://firm.com/", "role": "home",
                       "text": "Serving Greater Houston and surrounding areas."}])
    assert _names(rec) == {}
    assert "Greater Houston" in (rec["sa_unnamed_wording"] or "")
    assert rec["sa_unnamed_extra"] is True


def test_json_ld_area_served():
    html = ('<script type="application/ld+json">{"@type":"HVACBusiness","areaServed":["Katy, TX",'
            '{"@type":"City","name":"Bellaire"},"Harris County","77002"],'
            '"address":{"streetAddress":"1 Elm St","addressLocality":"Houston","postalCode":"77007"}}</script>')
    rec = AX.extract([{"url": "https://firm.com/", "role": "home", "html": html, "text": ""}])
    n = _names(rec)
    assert n["katy"] == "json-ld" and n["bellaire"] == "json-ld"
    assert rec["sa_counties"] == ["harris"]
    assert rec["sa_zips_explicit"] == ["77002"]
    assert rec["address_city"] == "Houston" and rec["address_source"] == "json-ld"


def test_url_slug():
    html = ('<a href="/areas-we-serve/katy-tx/">Katy</a> <a href="/ac-repair-sugar-land">x</a> '
            '<a href="/areas-we-serve/high-ridge/">x</a> <a href="https://other.com/areas/cypress">x</a> '
            '<a href="/blog/allen">x</a>')
    rec = AX.extract([{"url": "https://firm.com/", "role": "home", "html": html, "text": "Welcome"}],
                     home_url="https://firm.com/")
    n = _names(rec)
    assert n.get("katy") == "url slug" and n.get("sugar land") == "url slug"
    assert "ridge" not in n and "cypress" not in n and "allen" not in n


def test_area_page_line():
    rec = AX.extract([{"url": "https://firm.com/locations", "role": "area",
                       "text": "Our locations\nTomball\nwe also cover more"}])
    assert _names(rec) == {"tomball": "area page line"}


def test_best_how_kept():
    rec = AX.extract([{"url": "https://firm.com/a", "role": "home", "text": "Serving Katy today."},
                      {"url": "https://firm.com/b", "role": "home", "text": "AC repair in Katy, TX"}])
    assert _names(rec)["katy"] == "with TX"


def test_part_of_longer_name_not_counted():
    rec = AX.extract([{"url": "https://firm.com/", "role": "home",
                       "text": "Serving West University Place, Rice Military, Upper Kirby and Washington Avenue"}])
    n = _names(rec)
    assert "west university place" in n and "rice military" in n and "washington avenue" in n
    assert not {"west", "rice", "kirby", "washington"} & set(n)


def test_common_word_towns_need_tx():
    rec = AX.extract([{"url": "https://firm.com/", "role": "home",
                       "text": "Call today. Best service, home comfort. Areas we serve: Katy, Cool, Spring, Tomball"}])
    n = _names(rec)
    assert "call" not in n and "best" not in n and "comfort" not in n and "cool" not in n
    assert {"katy", "spring", "tomball"} <= set(n)
    rec = AX.extract([{"url": "https://firm.com/", "role": "home", "text": "AC repair in Comfort, TX"}])
    assert _names(rec) == {"comfort": "with TX"}


def test_houston_neighbourhoods_and_heading_words():
    rec = AX.extract([{"url": "https://firm.com/", "role": "home",
                       "text": "Proudly Serving Downtown, Midtown, Montrose, Greater Heights and the Galleria\n"
                               "Katy AC Repair\nMemorial Day Sale"}])
    n = _names(rec)
    assert {"downtown", "midtown", "montrose", "greater heights", "galleria"} <= set(n)
    assert "memorial" not in n


def test_places_joined_by_spaces_still_count():
    # menus and footers often come through as names separated by single spaces
    rec = AX.extract([{"url": "https://firm.com/", "role": "home",
                       "text": "Service Areas Bellaire West University Place Hunters Creek Village Katy Cypress Pearland"}])
    n = _names(rec)
    assert {"bellaire", "west university place", "katy", "cypress", "pearland"} <= set(n)
    assert "west" not in n


def test_malformed_link_is_skipped():
    html = '<a href="http://[request-service-menu-url]/x">x</a> <a href="/areas-we-serve/katy-tx/">Katy</a>'
    rec = AX.extract([{"url": "https://firm.com/", "role": "home", "html": html, "text": "Welcome"}],
                     home_url="https://firm.com/")
    assert _names(rec) == {"katy": "url slug"}
