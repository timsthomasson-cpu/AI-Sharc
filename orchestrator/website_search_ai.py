#!/usr/bin/env python3
"""Test: find firms' websites with OpenAI's web search (RUN_TASK=website_search_ai). Asked for by Tim 2026-12-20
("yes, add the open ai search to find websites") after the Brave search of 19 Dec found 1 website in 31 firms
while Tim found several by hand with Google and Bing.

Run on its own (RUN_TASK=website_search_ai) it is the 20 Dec TEST and writes nothing to the database: each firm's result is printed as one line starting
"AI-RESULT " followed by JSON, so the run can be compared with Brave and with Tim's sheet from the logs.
Spec v2.31 adds search_firm_ai to the website search (website_search.main) as the step after Brave.

Which firms: RUN_FIRM_IDS (comma separated), or by default every firm the Brave website search has looked at
(public.website_searches) plus Tim's hand-checked firms in TIM_FIRMS. Closed firms are skipped.

Per firm, one OpenAI Responses API call with the web_search tool (approximate location: the firm's town), asking for
the firm's own website. The answer and its citations give candidate addresses; directory, review, social and
builder hosts are dropped (rules/directories.py). At most MAX_READ candidates are read with the website reader
(website_search.read_page, home page and contact page) and judged by the same rule as the Brave search
(website_search.judge: a phone of the firm that no other-named firm holds, or the site's own name plus the
town or a ZIP in its area). The model's word alone never makes a website.
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import website_search as WS  # noqa: E402
from website_search import D, norm_phone, norm_text  # noqa: E402

TIM_FIRMS = ["apexhvac", "coldharbour-heating-and-air", "rice-brothers-mechanical", "max-comfort-ac",
             "absolute-comfort-air-conditioning-and-heating-inc", "commercial-hvac-of-houston", "nextgen",
             "thermotex-a-c-and-heating"]
MAX_READ = 3
URL_RE = re.compile(r"https?://[^\s)\]>\"'`,]+", re.I)
BARE_DOMAIN = re.compile(r"(?<![@\w.-])((?:[a-z0-9-]+\.)+(?:com|net|org|biz|us|co|info|pro|site|services|llc))\b(/[^\s)\]>\"'`,]*)?", re.I)


def prompt_for(firm):
    phones = ", ".join(WS.phone_text(p) for p in firm["phones"]) or "not known"
    town = firm.get("town") or "Houston"
    return ("Find the official website of this heating and air-conditioning business:\n"
            "Name: %s\nTown: %s, Texas\nPhone: %s\n\n"
            "Search the web, including the business's Google or Bing listing, for the website the business itself "
            "runs. Do not give directory, review, lead-generation or social media pages (Yelp, Angi, BBB, "
            "HomeAdvisor, Facebook and the like). The business may trade under a slightly different name. "
            "Answer with the website address alone on the first line, or NONE if you cannot find one; on the "
            "second line say in a few words how you know it is this business." % (firm["name"], town, phones))


def home_page(url):
    """scheme://host/ of an address; tracking tags, paths and fragments dropped."""
    import urllib.parse
    p = urllib.parse.urlsplit(url if "://" in url else "https://" + url)
    if not p.netloc:
        return None
    return "%s://%s/" % (p.scheme or "https", p.netloc.lower())


def candidate_urls(text, cites):
    """Addresses from the answer's first line, then the rest of the answer, then the citations; one per host,
    directory and shared hosts dropped."""
    found = []
    lines = (text or "").strip().splitlines()
    first = lines[0] if lines else ""
    for chunk in (first, text or ""):
        found += [u.rstrip(".;:") for u in URL_RE.findall(chunk)]
        found += ["https://" + m.group(1) + (m.group(2) or "") for m in BARE_DOMAIN.finditer(URL_RE.sub(" ", chunk))]
    found += [c.get("url") for c in cites or [] if c.get("url")]
    out, hosts = [], set()
    for u in found:
        u = home_page(u)   # the home page is read, as for Brave (Spec v2.31): a directory's deep listing page is never read
        if not u:
            continue
        h = D.host_of(u)
        if not h or h in hosts or D.is_directory_url(u):
            continue
        hosts.add(h)
        out.append(u)
    return out


def first_line_url(text):
    """The first-line address of the answer, cleaned like candidate_urls, or None (NONE, or no address)."""
    lines = (text or "").strip().splitlines()
    c = candidate_urls(lines[0] if lines else "", [])
    return c[0] if c else None


CANDIDATE_WHY = ("not readable", "neither a phone of the firm nor its name")


def unconfirmed_candidate(res):
    """Spec v2.31 change 2: the first-line address that was read and could be neither confirmed nor ruled out
    (unreadable, or readable without the firm's phone or name). Returns (url, note) or (None, None).
    A page held by another firm is turned into a candidate by the caller."""
    first = res.get("first_line")
    if not first or res.get("website"):
        return None, None
    for t in res.get("tried") or []:
        if t["url"] != first:
            continue
        why = t.get("why") or ""
        if any(why.startswith(w) for w in CANDIDATE_WHY):
            final = t.get("final_url") or first
            via = "" if D.host_of(final) == D.host_of(first) else " (reached from %s)" % first
            return final, "proposed by the OpenAI web search%s; not confirmed: %s" % (via, why)
    return None, None


def said_none(text):
    first = ((text or "").strip().splitlines() or [""])[0]
    return bool(re.match(r"\W*none\b", first, re.I))


def search_firm_ai(firm, ask, read=None, lead_phones=frozenset()):
    """ask(prompt, town) -> (text, citations). Returns a result dict (no database access)."""
    read = read or WS.read_page
    text, cites = ask(prompt_for(firm), firm.get("town"))
    cands = candidate_urls(text, cites)
    first = first_line_url(text)
    tried = []
    for url in cands[:MAX_READ]:
        try:
            page = read(url, firm["name"])
        except Exception as exc:  # noqa: BLE001 — one bad page never stops the run
            page = {"url": url, "final_url": url, "readable": False, "error": str(exc)[:200]}
        ok, method, why = WS.judge(firm, page, lead_phones)
        tried.append({"url": url, "final_url": page.get("final_url"), "accepted": ok, "why": why})
        if ok:
            return {"outcome": "website found", "website": page.get("final_url") or url, "method": method,
                    "why": why, "answer": (text or "")[:400], "candidates": cands, "tried": tried, "first_line": first}
    return {"outcome": "model said none" if said_none(text) and not cands else "no own website found",
            "website": None, "method": None, "why": None, "answer": (text or "")[:400],
            "candidates": cands, "tried": tried, "first_line": first}


def make_ask(model):
    import openai_shopping_query as OQ
    cfg = dict(OQ.PROVIDERS["openai"])

    def ask(prompt, town=None):
        location = {"type": "approximate", "country": "US", "region": "Texas", "city": town or "Houston"}
        resp, _, _ = OQ.ask(cfg, model, prompt, [], None, location)
        return OQ.text_and_citations(resp)
    return ask, cfg


def main():
    from db import connect
    import openai_shopping_query as OQ
    if not os.environ.get("OPENAI_API_KEY"):
        print("OPENAI_API_KEY not set")
        return 1
    cfg = dict(OQ.PROVIDERS["openai"])
    model = OQ.pick_model(cfg, "openai")
    ask, _ = make_ask(model)
    ids = [x.strip() for x in os.environ.get("RUN_FIRM_IDS", "").split(",") if x.strip()]
    count = {"searched": 0, "website found": 0, "no own website found": 0, "model said none": 0,
             "held by another firm": 0, "errors": 0, "skipped": 0}
    with connect() as con, con.cursor() as cur:
        if not ids:
            cur.execute("select distinct firm_id from public.website_searches")
            ids = sorted({r[0] for r in cur.fetchall()} | set(TIM_FIRMS))
        firms = WS.load_firms(cur, ids, None)
        print("website search (OpenAI web search) TEST: model %s, %d firms, writes nothing" % (model, len(firms)))
        for f in firms:
            if f["status"] in ("permanently closed", "temporarily closed"):
                count["skipped"] += 1
                continue
            count["searched"] += 1
            holders = WS.phone_holders(cur, f["firm_id"], f["phones"])
            leads = {p for p, names in holders.items() if any(n != norm_text(f["name"]) for n in names)}
            try:
                res = search_firm_ai(f, ask, lead_phones=leads)
            except Exception as exc:  # noqa: BLE001 — record and carry on
                count["errors"] += 1
                res = {"outcome": "error", "website": None, "why": str(exc)[:300], "candidates": [], "tried": []}
            if res.get("website"):
                held = WS.domain_holder(cur, f["firm_id"], res["website"])
                if held and norm_text(held[1]) != norm_text(f["name"]):
                    res["outcome"] = "held by another firm"
                    res["why"] = "%s is recorded for %s (%s)" % (res["website"], held[0], held[1])
            if res["outcome"] in count:
                count[res["outcome"]] += 1
            res.update(firm_id=f["firm_id"], name=f["name"], website_on_record=f["website"])
            print("AI-RESULT " + json.dumps(res))
            con.rollback()   # read-only: nothing is written
            time.sleep(1)
    print("done: %s" % ", ".join("%s %d" % kv for kv in count.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
