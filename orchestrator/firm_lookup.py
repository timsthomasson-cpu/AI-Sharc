#!/usr/bin/env python3
"""Look up agent-named firms that have no website, phone or Google place ID (RUN_TASK=firm_lookup).

Approved by Tim 2026-11-29 (Spec v2.14 §13 'Google place ID', lookup before audit):
  1. A Places text search for "<name>, <town>, TX". A result is accepted only when EXACTLY ONE result
     (a) has the firm's name (G1 normalisation, or one name's words contained in the other's) and
     (b) is in the firm's own area (firm_area.py) or at the street address the agent gave.
     This is the one case where a name match sets a place ID; every other rule in §13 stands.
  2. The accepted listing gives the firm its website, phone and Google place ID. If that place ID, website
     or phone already belongs to another firm in the list, the mention is a duplicate: its agent mentions
     are linked to that firm, the firm records it in merged_from, and the duplicate is no longer audited.
  3. Spec v2.29 (Tim 2026-12-17): nothing goes to the review queue. Several matching results are settled as
     for Google listings (v2.27): the one with the most reviews. No match: the firm stays without identity
     and is not audited ("identity not confirmed"). A place held by a firm outside its area is not
     merged (the firm stays without identity), and is reported.

Only the place ID, website, phone and address are written to the firm list (the firm's own contact
facts, as for the 2026-11-22 Google-confirmed load); no other Google content is stored.

Settings: GOOGLE_PLACES_API_KEY, DATABASE_URL; QUERY_LIKE (default 'hvac-houston-77002-%') limits which
queries' named firms are looked up; DRY_RUN=1 reports without writing.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "harness"))

import firm_area as FA  # noqa: E402
from aisharc_harness.evidence import google_places as GP  # noqa: E402
from aisharc_harness.rules.directories import AREA_WORDS  # noqa: E402
from aisharc_harness.rules.engine import norm_phone, norm_text  # noqa: E402

GENERIC = AREA_WORDS | {"the", "of", "tx", "texas"}
# Trade words that say what a firm does, not which firm it is. A name match must share at least one other word
# (2026-12-01: "Air Conditioning and Heating Houston" was matched to "Uptown Heating & Air Conditioning").
TRADE = {"ac", "air", "conditioning", "heating", "cooling", "hvac", "and", "repair", "repairs", "service", "services",
         "plumbing", "electric", "electrical", "mechanical", "company", "co", "inc", "llc", "systems", "a", "c"}


def words(name):
    n = norm_text(name).replace("air conditioning", "ac")
    return [w for w in n.split() if w not in GENERIC]


def name_matches(firm_name, place_name):
    if not place_name:
        return False
    if norm_text(firm_name) == norm_text(place_name):
        return True
    a, b = set(words(firm_name)), set(words(place_name))
    small, big = (a, b) if len(a) <= len(b) else (b, a)
    return len(small) >= 2 and small <= big and bool(small - TRADE)


def location_ok(place_address, agent_address, area=FA.HOUSTON_AREA):
    addr = place_address or ""
    if agent_address:
        m = re.match(r"\s*(\d+)\s", agent_address)
        if m:
            return addr.strip().startswith(m.group(1) + " ")
    return area.has_address(addr)


TODAY = __import__("datetime").date.today().isoformat()


def classify(firm, places):
    hits = [p for p in places
            if name_matches(firm["name"], GP._place_name(p)) and location_ok(p.get("formattedAddress"), firm["address"], FA.of(firm))]
    ids = list(dict.fromkeys(p.get("id") for p in hits if p.get("id")))
    if len(ids) == 1:
        return "accepted", hits[0]
    if len(ids) > 1:
        # Spec v2.29: settled as for Google listings (v2.27 s.13 rule 1), most reviews.
        return "accepted", max(hits, key=lambda p: p.get("userRatingCount") or 0)
    return "no match", None


def holder(cur, firm, pid, site, phone, address=None):
    """Spec v2.32 (Tim 2026-12-20: "if we cannot have a 70% confidence they are the same firm, we should not
    merge"): the record the accepted Google listing belongs to, if any. Every record holding the listing's place
    ID, website or phone is scored with public.match_confidence(); the best at 70% or more is returned. A record
    that holds the website or phone but scores below 70% is a clash: not merged and not written. Returns
    (row, clash, scores)."""
    cur.execute("""select distinct f.firm_id from firms f left join firm_phones p on p.firm_id = f.firm_id
                    where f.firm_id <> %s and coalesce(f.notes, '') !~ 'Merged into [a-z0-9-]+'
                      and ((%s::text is not null and f.google_place_id = %s::text)
                           or (%s::text is not null and f.website_url is not null
                               and public.website_host(f.website_url) = public.website_host(%s::text))
                           or (%s::text is not null and (public.phone_digits(f.unique_primary_phone) = public.phone_digits(%s::text)
                                                         or p.phone = public.phone_digits(%s::text))))""",
                (firm["firm_id"], pid, pid, site, site, phone, phone, phone))
    cands = [r[0] for r in cur.fetchall()]
    scores = []
    for c in cands:
        cur.execute("select confidence, reasons from public.match_confidence(%s, %s, %s, %s, %s, %s, %s)",
                    (firm["name"], phone, site, pid, address, "%s, TX" % (firm.get("town") or "Houston"), c))
        conf, why = cur.fetchone()
        scores.append((conf or 0, c, why))
    scores.sort(key=lambda x: (-x[0], x[1]))
    if scores and scores[0][0] >= 70:
        return (scores[0][1],), None, scores
    if scores:
        return None, "held by %s (confidence %d%%: %s)" % (scores[0][1], scores[0][0], scores[0][2]), scores
    return None, None, scores


def main():
    from db import connect
    key = GP.api_key()
    if not key:
        print("GOOGLE_PLACES_API_KEY not set")
        return 1
    dry = os.environ.get("DRY_RUN") == "1"
    like = os.environ.get("QUERY_LIKE", "hvac-houston-77002-%")
    out = {"accepted": 0, "merged": 0, "held outside its area": 0, "held by another firm": 0, "no match": 0, "search failed": 0}
    with connect() as con, con.cursor() as cur:
        cur.execute("""select distinct f.firm_id, f.name, f.address, coalesce(f.town, 'Houston')
                       from firms f join agent_run_firms m on m.firm_id = f.firm_id join agent_runs r using (run_id)
                       where r.query_id like %s and f.website_url is null and f.unique_primary_phone is null
                         and f.google_place_id is null order by f.firm_id""", (like,))
        firms = [dict(zip(("firm_id", "name", "address", "town"), row)) for row in cur.fetchall()]
        FA.attach(cur, firms)
        print("%d firms to look up (%s)" % (len(firms), "dry run" if dry else "writing"))
        cur.execute("select candidate_firm_id from firm_review_queue where status = 'open' and reason = 'conflict on place ID'")
        held = {r[0] for r in cur.fetchall()}
        for firm in firms:
            if firm["firm_id"] in held:
                print("%s: skipped, place-ID conflict waiting for a person" % firm["firm_id"])
                continue
            query = "%s, %s, TX" % (firm["name"], firm["town"])
            ok, places, reason = GP.text_search(query, key)
            if not ok:
                out["search failed"] += 1
                print("%s: search failed (%s)" % (firm["firm_id"], reason))
                continue
            outcome, place = classify(firm, places)
            if outcome != "accepted":
                out[outcome] += 1
                print("%s: %s (%d results)" % (firm["firm_id"], outcome, len(places)))
                continue
            pid, site = place.get("id"), place.get("websiteUri")
            phone = place.get("nationalPhoneNumber") or place.get("internationalPhoneNumber")
            host = GP.norm_website(site)
            row, clash, _ = holder(cur, firm, pid, site, phone, place.get("formattedAddress"))
            if clash:
                out["held by another firm"] += 1
                print("%s: %s -> not merged (below 70%%, Spec v2.32), identity not confirmed" % (firm["firm_id"], clash))
                continue
            if row:
                cur.execute("select address from firms where firm_id = %s", (row[0],))
                taddr = (cur.fetchone() or [None])[0]
                if taddr and re.search(r"\b\d{5}\b", taddr) and not FA.of(firm).has_address(taddr):
                    # 2026-11-29 and 2026-12-01: Service Experts Houston was merged into a San Antonio record that
                    # holds the Houston place ID. A firm outside this firm's area is never a merge target here.
                    out["held outside its area"] += 1
                    print("%s: place %s is held by %s outside its area (%s) -> not merged, identity not confirmed" % (firm["firm_id"], pid, row[0], taddr))
                    continue
                target = row[0]
                cur.execute("select coalesce(notes, '') from firms where firm_id = %s", (firm["firm_id"],))
                if re.search(r"not the same business as %s\b" % re.escape(target), (cur.fetchone() or [""])[0]):
                    # A merge Tim undid is never redone (2026-12-20: Spring Branch AC and Crawford And Family HVAC).
                    out["held by another firm"] += 1
                    print("%s: merge into %s was undone by Tim -> not merged, identity not confirmed" % (firm["firm_id"], target))
                    continue
                out["merged"] += 1
                print("%s: same firm as %s (place %s) -> merged" % (firm["firm_id"], target, pid))
                if not dry:
                    cur.execute("update agent_run_firms set firm_id = %s, matched_firm = (select name from firms where firm_id = %s), "
                                "match_status = 'matched' where firm_id = %s", (target, target, firm["firm_id"]))
                    cur.execute("update firms set merged_from = coalesce(merged_from, '[]'::jsonb) || to_jsonb(%s::text), "
                                "google_place_id = coalesce(google_place_id, %s::text) where firm_id = %s", (firm["firm_id"], pid, target))
                    cur.execute("update firms set notes = concat_ws(' ', notes, %s::text) where firm_id = %s",
                                ("Merged into %s by the Google lookup of %s; no longer audited." % (target, TODAY), firm["firm_id"]))
            else:
                out["accepted"] += 1
                print("%s: accepted place %s (%s)" % (firm["firm_id"], pid, host or "no website"))
                if not dry:
                    cur.execute("""update firms set google_place_id = %s::text, website_url = %s::text,
                                     unique_primary_phone = %s::text, address = coalesce(address, %s::text),
                                     verification_status = 'verified',
                                     notes = concat_ws(' ', notes, %s::text) where firm_id = %s""",
                                (pid, site, phone, place.get("formattedAddress"),
                                 "Google place found by name and town, %s lookup (Tim's rule; Spec v2.29: most reviews if several)." % TODAY, firm["firm_id"]))
            if not dry:
                con.commit()
        if not dry:
            con.commit()
    print("done: %s" % ", ".join("%s %d" % kv for kv in out.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
