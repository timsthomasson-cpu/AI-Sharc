"""Spec v2.30: website search with Brave (change 1), directory and shared hosts (change 2), and
directory listings taken off the firm list (change 3). Cases from Tim's check of 70 Houston firms,
19 Dec 2026."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "orchestrator"))

import website_search as W  # noqa: E402
from aisharc_harness.rules import directories as D  # noqa: E402


# --- change 2: directory hosts ------------------------------------------------------------------

def test_tims_directories_are_not_websites():
    for url in ("https://hvacservice.io/tx/houston/alex-carry-heating-and-cooling-system",
                "https://www.bizapedia.com/tx/drews-a-c-and-heating-llc.html",
                "https://centralacsystemguide.com/installation-professionals/alina-llc/",
                "https://progressive-heating-air.ductwood.com/",
                "https://www.chamberofcommerce.com/business-directory/texas/houston/hvac-contractor/1-rj",
                "https://www.networx.com/c.rj-ac-heating-llc",
                "https://www.bing.com/maps/search?q=x", "https://system-solution.my.canva.site/x",
                "http://www.besthvacrepairservicesnearme.net/hvac-houston-texas"):
        assert D.is_directory_url(url), url


def test_own_websites_are_not_directories():
    for url in ("https://thermotexacandheat.com/", "https://www.commercialhvacofhouston.com/",
                "https://apexachouston.com/", "https://hvacserviceshoustontx.com/"):
        assert not D.is_directory_url(url), url


# --- change 3: generic names ----------------------------------------------------------------------

def test_generic_names_from_tims_sheet():
    for name in ("AC Repair TX", "Air Conditioning Repair / AC Repair TX", "Air Duct Repair Services",
                 "Air Conditioning and Heating Installations (directory listing)", "Houston AirConditioning",
                 "Houston HVAC Repair Company", "Houston City HVAC Services"):
        assert D.is_generic_name(name, "Houston"), name


def test_real_firm_names_are_not_generic():
    for name in ("Active AC Repair Houston", "Commercial AC Repair Houston", "ThermoTex A/C and Heating",
                 "Zenith HVAC Repair Houston", "Precision AC Repair", "Ice House Air Conditioning",
                 "HVAC Master Houston", "Comfort Star"):
        assert not D.is_generic_name(name, "Houston"), name


def test_generic_name_with_website_or_google_stays_a_firm():
    firm = {"name": "HVAC Services Houston, TX", "phones": ["2815490799"], "town": "Houston"}
    assert W.is_directory_record(firm, True, False, {}) is None
    assert W.is_directory_record(firm, False, True, {}) is None
    assert W.is_directory_record(firm, False, False, {}) == "generic name"
    # Tim 2026-12-19: a Facebook page (Meta place) keeps it a firm, scored as a no-website firm.
    assert W.is_directory_record(firm, False, False, {}, has_facebook=True) is None


def test_shared_lead_number():
    firm = {"name": "Progressive Heating & Air", "phones": ["8323044458"], "town": "Houston"}
    holders = {"8323044458": {"ac repair tx", "air conditioning heating installations directory listing"}}
    assert W.is_directory_record(firm, False, False, holders) == "shared lead number"
    assert W.is_directory_record(firm, False, False, {"8323044458": set()}) is None


# --- change 1: searches and acceptance ----------------------------------------------------------

def test_queries():
    q = W.queries_for({"name": "Air City AC & Heating LLC", "phones": ["7138047005"], "town": "Houston"})
    assert q == ['"Air City AC & Heating LLC" Houston TX', '"(713) 804-7005"',
                 '"Air City AC & Heating LLC" Houston TX website']
    q = W.queries_for({"name": "X Air", "phones": ["2816648961", "2818336740"], "town": "Houston"})
    assert q[2] == '"(281) 833-6740"'
    assert len(W.queries_for({"name": "R.A.M.S. Hvac", "phones": [], "town": "Houston"})) == 2


FIRM = {"name": "ThermoTex A/C and Heating", "phones": ["7132496132"], "town": "Houston"}


def page(**kw):
    p = {"url": "https://firm-example.com/", "final_url": "https://firm-example.com/", "readable": True, "parked": False,
         "text": "", "site_name": None, "phones": []}
    p.update(kw)
    return p


def test_phone_match_accepted():
    ok, method, _ = W.judge(FIRM, page(phones=["(713) 249 - 6132", "713-249-6132"], text="ThermoTex A/C and Heating"))
    assert ok and method == "phone and name"


def test_name_and_area_accepted_only_with_both():
    firm = {"name": "R.A.M.S. HVAC", "phones": [], "town": "Houston"}
    assert W.judge(firm, page(site_name="R.A.M.S. Hvac", text="Serving Houston, TX 77037"))[0]
    assert not W.judge(firm, page(site_name="R.A.M.S. Hvac", text="Serving Joshua, TX 76058"))[0]
    # Tim's NextGen check: a look-alike name with another phone is not the firm.
    nextgen = {"name": "NextGen Air Condition Repair Houston", "phones": ["2814730477"], "town": "Houston"}
    assert not W.judge(nextgen, page(site_name="NexGen Air", phones=["(817) 893-6010"], text="Joshua TX"))[0]


def test_parked_unreadable_or_directory_rejected():
    assert not W.judge(FIRM, page(readable=False))[0]
    assert not W.judge(FIRM, page(parked=True, phones=["7132496132"]))[0]
    assert not W.judge(FIRM, page(final_url="https://hvacservice.io/tx/houston/x", phones=["7132496132"]))[0]


def test_search_firm_stops_at_first_accepted_and_lists_directories():
    calls = []

    def search(q):
        calls.append(q)
        return [{"url": "https://hvacservice.io/tx/houston/thermotex", "title": "ThermoTex A/C and Heating",
                 "excerpt": "(713) 249-6132"},
                {"url": "https://www.facebook.com/thermotex", "title": "ThermoTex", "excerpt": ""},
                {"url": "https://thermotexacandheat.com/about", "title": "ThermoTex", "excerpt": ""}]

    def read(url, name):
        assert url == "https://thermotexacandheat.com/"
        return page(url=url, final_url=url, phones=["(713) 249-6132"], site_name="ThermoTex A/C and Heating")

    res = W.search_firm(FIRM, search=search, read=read, pause=0)
    assert res["outcome"] == "website found" and res["website"] == "https://thermotexacandheat.com/"
    assert res["method"] == "phone and name" and len(calls) == 1
    assert res["directory_listings"][0]["url"].startswith("https://hvacservice.io/")


def test_search_firm_no_website():
    res = W.search_firm({"name": "Zenith HVAC Repair Houston", "phones": ["7134296593"], "town": "Houston"},
                        search=lambda q: [], read=lambda u, n: page(), pause=0)
    assert res["outcome"] == "no own website found" and len(res["queries"]) == 3


def test_needs_search():
    base = {"status": None, "website": None, "access_reason": None}
    assert W.needs_search(dict(base))[0]
    assert not W.needs_search(dict(base, status="permanently closed"))[0]
    assert W.needs_search(dict(base, website="https://hvacservice.io/tx/x"))[0]
    assert W.needs_search(dict(base, website="https://a.com", access_reason="PARKED"))[0]
    assert not W.needs_search(dict(base, website="https://a.com", access_reason="CERT-INVALID"))[0]
    assert not W.needs_search(dict(base, website="https://a.com"))[0]


def test_read_page_with_the_website_reader(monkeypatch):
    from aisharc_harness.evidence import fetchers as F
    from aisharc_harness.rules.engine import Evidence
    html = ("<html><head><title>ThermoTex A/C and Heating</title></head><body><h1>ThermoTex A/C and Heating</h1>"
            "<p>Call (713) 249-6132. Serving Houston TX 77002 with AC repair and installation. " + "x " * 400 +
            "</p></body></html>")
    ev = Evidence("website-html", "https://thermotexacandheat.com/", "2026-12-19", exact=html, accessible=True)
    monkeypatch.setattr(F, "fetch_website", lambda url: {"initial_html": ev, "rendered": None,
                                                          "text": F.html_to_text(html)})
    page = W.read_page("https://thermotexacandheat.com/", "ThermoTex A/C and Heating")
    assert page["readable"] and not page["parked"]
    assert W.judge(FIRM, page)[:2] == (True, "phone and name")


def test_a_page_that_raises_is_not_readable():
    def boom(url, name):
        raise RuntimeError("reader failed")
    res = W.search_firm(FIRM, search=lambda q: [{"url": "https://a-firm.com/"}], read=boom, pause=0)
    assert res["outcome"] == "no own website found" and res["tried"][0]["why"] == "not readable"


def test_a_shared_lead_number_does_not_prove_a_website():
    firm = {"name": "AC Repair TX", "phones": ["8323044489"], "town": "Houston"}
    p = page(final_url="https://carpetcleaning-seabrooktx.com/", phones=["(832) 304-4489"], text="AC Repair TX")
    assert W.judge(firm, p)[0]
    assert not W.judge(firm, p, lead_phones={"8323044489"})[0]


def test_loose_phone_format_is_read():
    found = [W.norm_phone(x) for x in W.LOOSE_PHONE.findall("Jeremy Horn (713) 249 - 6132, office 281.555.0101")]
    assert "7132496132" in found and "2815550101" in found


def test_contact_link():
    html = '<a href="/services">Services</a><a href="https://thermotexacandheat.com/contact">Contact</a>'
    assert W.contact_link(html, "https://thermotexacandheat.com/") == "https://thermotexacandheat.com/contact"
    assert W.contact_link('<a href="https://other.com/contact">Contact</a>', "https://thermotexacandheat.com/") is None


def test_phone_on_the_contact_page(monkeypatch):
    from aisharc_harness.evidence import fetchers as F
    from aisharc_harness.rules.engine import Evidence
    home = ('<html><head><title>ThermoTex A/C and Heating</title></head><body><h1>ThermoTex A/C and Heating</h1>'
            '<a href="/contact">Contact</a><p>' + "Heating and cooling done right. " * 60 + '</p></body></html>')
    contact = "<html><body>Jeremy Horn (713) 249 - 6132</body></html>"
    ev = Evidence("website-html", "https://thermotexacandheat.com/", "2026-12-19", exact=home, accessible=True)
    monkeypatch.setattr(F, "fetch_website", lambda url: {"initial_html": ev, "rendered": None, "text": F.html_to_text(home)})
    monkeypatch.setattr(F, "fetch_url", lambda url: Evidence("website-html", url, "2026-12-19", exact=contact, accessible=True))
    page = W.read_page("https://thermotexacandheat.com/", "ThermoTex A/C and Heating")
    assert page["contact_url"] == "https://thermotexacandheat.com/contact"
    assert W.judge(FIRM, page)[:2] == (True, "phone and name")


def test_v233_phone_without_the_name_is_not_enough():
    firm = {"name": "Dr. Mechanical", "phones": ["7133435355"], "town": "Houston"}
    p = page(final_url="https://caremanairsystems.com/", site_name="Careman Air Systems", phones=["(713) 343-5355"],
             text="Careman Air Systems - AC repair in Houston TX 77074")
    ok, how, why = W.judge(firm, p)
    assert not ok and "not the firm's name" in why
    foster = {"name": "Foster AC and Heating", "phones": ["2816093239"], "town": "Houston"}
    assert not W.judge(foster, page(site_name="Master HVAC Solutions", phones=["(281) 609-3239"],
                                    text="Master HVAC Solutions Copperfield Place TX"))[0]


def test_v233_name_on_page_variants():
    assert W.name_on_page("3 Echo 1 LLC", None, "Welcome to 3Echo1 heating and air")
    assert W.name_on_page("Space City Air Solutions", "Space City Air Solutions | Houston", "")
    assert W.name_on_page("Cypress Comfort Systems", None, "Cypress Comfort - AC repair")
    assert not W.name_on_page("Houston AC Repair", None, "AC repair in Houston by Smith Mechanical")
    assert W.name_on_page("Houston AC Repair", None, "Houston AC Repair - call us")
