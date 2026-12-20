#!/usr/bin/env python3
"""Test: the website on a firm's Google listing (RUN_TASK=website_search_google). Tim 2026-12-20: "You can find
the website on most of these by searching for the company name and clicking the 'Website' button" -- "yes".

This is a TEST. It writes nothing to the database: one "GRESULT " + JSON line per firm, for a comparison sheet.
Firms: RUN_FIRM_IDS, or by default every active firm with a current Houston 77002 task 2 audit and no website.

Per firm (Google Places API, the same calls as the audit and the firm lookup):
  1. text search "name, town, TX"; if no listing matches, text search by each phone (at most two);
  2. a listing is the firm's when its phone is one of the firm's phones, or its name matches the firm's
     (firm_lookup.name_matches) and its address is in the Houston area (ZIP 77xxx);
  3. its Website field (websiteUri -- the "Website" button) is read with the website reader, home and contact
     page, and accepted only by the website search's rule (website_search.judge: a phone of the firm that is not a
     lead number, or the site's own name plus the town or a Houston ZIP). Directory and shared hosts are dropped.
Only the place ID and, once confirmed on the firm's own site, the website address would ever be kept (Spec s.4).
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "harness"))

import website_search as WS  # noqa: E402
from website_search import D, norm_phone, norm_text  # noqa: E402

ZIP = re.compile(r"\b(7[0-9]{4})\b")


def place_phone(p):
    return norm_phone(p.get("nationalPhoneNumber") or p.get("internationalPhoneNumber") or "")


def place_is_firm(firm, p):
    import firm_lookup as FL
    ph = place_phone(p)
    if ph and ph in set(firm["phones"]):
        return "phone"
    name = (p.get("displayName") or {}).get("text") or ""
    z = ZIP.search(p.get("formattedAddress") or "")
    if FL.name_matches(firm["name"], name) and z and z.group(1).startswith("77"):
        return "name and Houston-area address"
    return None


def find_listing(firm, key, search):
    queries = ["%s, %s, TX" % (firm["name"], firm.get("town") or "Houston")]
    queries += [WS.phone_text(p) for p in firm["phones"][:2]]
    tried = []
    for q in queries:
        ok, places, reason = search(q, key)
        tried.append({"q": q, "ok": ok, "n": len(places or []), "reason": None if ok else reason})
        if not ok:
            continue
        hits = [(p, place_is_firm(firm, p)) for p in places or []]
        hits = [(p, how) for p, how in hits if how]
        if len(hits) == 1:
            return hits[0][0], hits[0][1], tried
        if len(hits) > 1:
            phone_hits = [(p, how) for p, how in hits if how == "phone"]
            if len(phone_hits) == 1:
                return phone_hits[0][0], "phone", tried
            return None, "several listings match", tried
    return None, None, tried


def search_firm_google(firm, key, search, read=None, lead_phones=frozenset()):
    read = read or WS.read_page
    place, how, tried = find_listing(firm, key, search)
    res = {"queries": tried, "listing": None, "listing_website": None, "outcome": None, "website": None, "why": None}
    if not place:
        res["outcome"] = how or "no listing found"
        return res
    res["listing"] = {"place_id": place.get("id"), "name": (place.get("displayName") or {}).get("text"), "matched_on": how}
    site = place.get("websiteUri")
    res["listing_website"] = site
    if not site:
        res["outcome"] = "listing has no website"
        return res
    if D.is_directory_url(site):
        res["outcome"] = "listing website is a directory or shared host"
        return res
    try:
        page = read(site, firm["name"])
    except Exception as exc:  # noqa: BLE001
        page = {"url": site, "final_url": site, "readable": False, "error": str(exc)[:200]}
    ok, method, why = WS.judge(firm, page, lead_phones)
    res["why"] = why
    if ok:
        res.update(outcome="website found", website=page.get("final_url") or site, method=method)
    else:
        res["outcome"] = "listing website not confirmed"
    return res


def main():
    from db import connect
    from aisharc_harness.evidence import google_places as GP
    key = GP.api_key()
    if not key:
        print("GOOGLE_PLACES_API_KEY not set")
        return 1
    ids = [x.strip() for x in os.environ.get("RUN_FIRM_IDS", "").split(",") if x.strip()]
    count = {}
    with connect() as con, con.cursor() as cur:
        if not ids:
            cur.execute("""select distinct f.firm_id from firms f join official_audits o on o.firm_id = f.firm_id
                            and o.current_official and o.query_id = 'hvac-houston-77002-t2'
                           where f.website_url is null
                             and coalesce(f.firm_status, '') not in ('permanently closed', 'temporarily closed', 'directory listing')""")
            ids = sorted(r[0] for r in cur.fetchall())
        firms = WS.load_firms(cur, ids, None)
        print("website search (Google listing website) TEST: %d firms, writes nothing" % len(firms))
        for f in firms:
            holders = WS.phone_holders(cur, f["firm_id"], f["phones"])
            leads = {p for p, names in holders.items() if any(n != norm_text(f["name"]) for n in names)}
            try:
                res = search_firm_google(f, key, GP.text_search, lead_phones=leads)
            except Exception as exc:  # noqa: BLE001
                res = {"outcome": "error", "why": str(exc)[:300]}
            res.update(firm_id=f["firm_id"], name=f["name"])
            count[res["outcome"]] = count.get(res["outcome"], 0) + 1
            print("GRESULT " + json.dumps(res))
            con.rollback()
            time.sleep(0.3)
    print("done: " + ", ".join("%s %d" % kv for kv in sorted(count.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
