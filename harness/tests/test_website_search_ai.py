"""OpenAI web-search website test (RUN_TASK=website_search_ai, Tim 2026-12-20): candidates come from the
model's answer and citations, directory hosts are dropped, and only the Brave search's judge accepts a site."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "..", "orchestrator"))

import website_search_ai as A  # noqa: E402

FIRM = {"firm_id": "commercial-hvac-of-houston", "name": "Commercial HVAC of Houston", "town": "Houston",
        "phones": ["7135550101"]}


def test_candidates_first_line_bare_domain_and_citations():
    text = "commercialhvacofhouston.com\nIts contact page shows (713) 555-0101."
    cites = [{"url": "https://www.yelp.com/biz/x"}, {"url": "https://www.commercialhvacofhouston.com/contact?utm_source=openai"},
             {"url": "https://other-site.com/about#x"}]
    c = A.candidate_urls(text, cites)
    assert c[0] == "https://commercialhvacofhouston.com/"
    assert not any("yelp" in u for u in c)
    assert "https://other-site.com/" in c
    assert not any("utm_" in u for u in c)


def test_directory_answers_dropped():
    c = A.candidate_urls("https://hvacservice.io/tx/houston/r-a-m-s-hvac\nlisted there", [])
    assert c == []


def test_none_answer():
    res = A.search_firm_ai(FIRM, lambda p, town=None: ("NONE\nNo website found.", []), read=None)
    assert res["outcome"] == "model said none" and res["website"] is None


def test_accepts_only_on_judge():
    def read(url, name):
        good = "commercialhvacofhouston" in url
        return {"url": url, "final_url": url, "readable": True, "parked": False, "text": "Commercial HVAC of Houston",
                "site_name": None, "phones": ["(713) 555-0101"] if good else []}
    ask = lambda p, town=None: ("https://wrong-hvac.com\n", [{"url": "https://www.commercialhvacofhouston.com/"}])
    res = A.search_firm_ai(FIRM, ask, read=read)
    assert res["outcome"] == "website found"
    assert "commercialhvacofhouston" in res["website"] and res["method"] == "phone and name"
    assert res["tried"][0]["accepted"] is False


def test_lead_phone_not_enough():
    def read(url, name):
        return {"url": url, "final_url": url, "readable": True, "parked": False, "text": "",
                "site_name": None, "phones": ["7135550101"]}
    res = A.search_firm_ai(FIRM, lambda p, town=None: ("https://lead-page.com", []), read=read, lead_phones={"7135550101"})
    assert res["website"] is None


def test_prompt_names_firm_town_phone():
    p = A.prompt_for(FIRM)
    assert "Commercial HVAC of Houston" in p and "Houston, Texas" in p and "(713) 555-0101" in p


# --- Spec v2.31 --------------------------------------------------------------------------------------

import website_search as W  # noqa: E402
from aisharc_harness.rules import directories as D  # noqa: E402


def test_v231_directory_and_dev_hosts():
    for url in ("https://pros411.com/en/pro/system-solution-air-conditioning-and-heating-houston-tx",
                "https://contractors.curbwaste.com/hvac/tx/harris-county/max-comfort-ac-houston/",
                "https://ricebrothersmechanical-dev.ciwebgroup.com/", "https://staging.example.com/",
                "https://dev.somefirm.com/", "https://somefirm-staging.wpengine.com/"):
        assert D.is_directory_url(url), url
    for url in ("https://ricebrothersmechanical.com/", "https://test.com/", "https://devonair.com/",
                "https://www.preview-hvac.com/"):
        assert not D.is_directory_url(url), url


def test_v231_names_match_spacing_and_trailing_town():
    assert W.names_match("Cold Harbour Heating and Air Houston", "Coldharbour Heating & Air", "Houston")
    assert W.names_match("Cold Harbour Heating & Air Katy TX", "Coldharbour Heating & Air", "Katy")
    assert not W.names_match("Commercial HVAC Advisors", "Commercial HVAC of Houston", "Houston")
    assert not W.names_match("Nick's Plumbing & Air Conditioning", "Nick's Air Conditioning Services", "Houston")


def test_v231_candidate_unreadable_or_unconfirmed():
    def read(url, name):
        if "maxcomfort" in url:
            return {"url": url, "final_url": url, "readable": False}
        return {"url": url, "final_url": "https://www.airtechofkaty.com/", "readable": True, "parked": False,
                "text": "Katy", "site_name": "Air Tech of Katy", "phones": ["2812010545"]}
    firm = {"name": "Max Comfort AC", "town": "Houston", "phones": ["8328167433"]}
    res = A.search_firm_ai(firm, lambda p, town=None: ("https://maxcomfortac.com/\nsite", []), read=read)
    url, note = A.unconfirmed_candidate(res)
    assert url == "https://maxcomfortac.com/" and "not readable" in note
    firm = {"name": "Absolute Comfort Air Conditioning And Heating Inc.", "town": "Houston", "phones": ["2815505640"]}
    res = A.search_firm_ai(firm, lambda p, town=None: ("https://www.absolutecomfortair.com/\nads", []), read=read)
    url, note = A.unconfirmed_candidate(res)
    assert url == "https://www.airtechofkaty.com/" and "reached from" in note


def test_v231_no_candidate_for_parked_none_or_directory():
    def read(url, name):
        return {"url": url, "final_url": url, "readable": True, "parked": True, "text": "", "phones": []}
    firm = {"name": "Active AC Repair Houston", "town": "Houston", "phones": ["7135550100"]}
    res = A.search_firm_ai(firm, lambda p, town=None: ("activeacrepairhouston.com\nx", []), read=read)
    assert A.unconfirmed_candidate(res) == (None, None)
    res = A.search_firm_ai(firm, lambda p, town=None: ("NONE\nnothing", [{"url": "https://pros411.com/en/pro/x"}]), read=read)
    assert A.unconfirmed_candidate(res) == (None, None)


def test_v231_openai_step_after_brave():
    firm = {"name": "Rice Brothers Mechanical", "town": "Houston", "phones": ["8323560911"]}
    brave = {"outcome": "no own website found", "website": None, "method": None, "why": None,
             "queries": [{"q": "x", "results": 20}], "tried": [], "directory_listings": []}

    def ask(p, town=None):
        return "https://ricebrothersmechanical.com/\nphone", []
    import website_search_ai as AI
    orig = AI.WS.read_page
    AI.WS.read_page = lambda url, name: {"url": url, "final_url": url, "readable": True, "parked": False,
                                         "text": "Rice Brothers Mechanical, Houston", "site_name": None, "phones": ["(832) 356-0911"]}
    try:
        res, cand, note = W.add_openai_step(firm, brave, ask)
    finally:
        AI.WS.read_page = orig
    assert res["website"] == "https://ricebrothersmechanical.com/" and res["method"].startswith("openai web search")
    assert res["queries"][-1]["q"] == "openai web search" and cand is None


def test_v231_deep_directory_page_read_as_home_page():
    """20 Dec run: listing pages on hvac-usa.nears.me and hvac.contractorsestimates.com showed the firm's phone and
    were accepted. Candidates are read at their home page, and both hosts are directories."""
    c = A.candidate_urls("https://www.firm-site.com/contact-us?utm_source=x\nok", [])
    assert c == ["https://www.firm-site.com/"]
    for url in ("https://hvac-usa.nears.me/hvac-contractor/united-states/texas/houston-1/x/",
                "https://hvac.contractorsestimates.com/listing/houston-hvac-repair-company"):
        assert D.is_directory_url(url), url
