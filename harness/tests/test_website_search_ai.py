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
    assert c[0] == "https://commercialhvacofhouston.com"
    assert not any("yelp" in u for u in c)
    assert "https://other-site.com/about" in c
    assert not any("utm_" in u for u in c)


def test_directory_answers_dropped():
    c = A.candidate_urls("https://hvacservice.io/tx/houston/r-a-m-s-hvac\nlisted there", [])
    assert c == []


def test_none_answer():
    res = A.search_firm_ai(FIRM, lambda p: ("NONE\nNo website found.", []), read=None)
    assert res["outcome"] == "model said none" and res["website"] is None


def test_accepts_only_on_judge():
    def read(url, name):
        good = "commercialhvacofhouston" in url
        return {"url": url, "final_url": url, "readable": True, "parked": False, "text": "Houston",
                "site_name": None, "phones": ["(713) 555-0101"] if good else []}
    ask = lambda p: ("https://wrong-hvac.com\n", [{"url": "https://www.commercialhvacofhouston.com/"}])
    res = A.search_firm_ai(FIRM, ask, read=read)
    assert res["outcome"] == "website found"
    assert "commercialhvacofhouston" in res["website"] and res["method"] == "phone"
    assert res["tried"][0]["accepted"] is False


def test_lead_phone_not_enough():
    def read(url, name):
        return {"url": url, "final_url": url, "readable": True, "parked": False, "text": "",
                "site_name": None, "phones": ["7135550101"]}
    res = A.search_firm_ai(FIRM, lambda p: ("https://lead-page.com", []), read=read, lead_phones={"7135550101"})
    assert res["website"] is None


def test_prompt_names_firm_town_phone():
    p = A.prompt_for(FIRM)
    assert "Commercial HVAC of Houston" in p and "Houston, Texas" in p and "(713) 555-0101" in p
