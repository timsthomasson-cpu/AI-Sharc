#!/usr/bin/env python3
"""Look up agent-named firms that have no website, phone or Google place ID (RUN_TASK=firm_lookup).

Approved by Tim 2026-11-29 (Spec v2.14 §13 'Google place ID', lookup before audit):
  1. A Places text search for "<name>, <town>, TX". A result is accepted only when EXACTLY ONE result
     (a) has the firm's name (G1 normalisation, or one name's words contained in the other's) and
     (b) is in the Houston area (ZIP 770xx-775xx) or at the street address the agent gave.
     This is the one case where a name match sets a place ID; every other rule in §13 stands.
  2. The accepted listing gives the firm its website, phone and Google place ID. If that place ID, website
     or phone already belongs to another firm in the list, the mention is a duplicate: its agent mentions
     are linked to that firm, the firm records it in merged_from, and the duplicate is no longer audited.
  3. Several matching results, or none, go to the review queue; the firm stays without identity and is
     not audited ("identity not confirmed").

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

from aisharc_harness.evidence import google_places as GP  # noqa: E402
from aisharc_harness.rules.engine import norm_phone, norm_text  # noqa: E402

HOUSTON_ZIP = re.compile(r"\b(77[0-5]\d\d)\b")
GENERIC = {"the", "of", "houston", "tx", "texas"}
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


def location_ok(place_address, agent_address):
    addr = place_address or ""
    if agent_address:
        m = re.match(r"\s*(\d+)\s", agent_address)
        if m:
            return addr.strip().startswith(m.group(1) + " ")
    return bool(HOUSTON_ZIP.search(addr))


def classify(firm, places):
    hits = [p for p in places
            if name_matches(firm["name"], GP._place_name(p)) and location_ok(p.get("formattedAddress"), firm["address"])]
    ids = list(dict.fromkeys(p.get("id") for p in hits if p.get("id")))
    if len(ids) == 1:
        return "accepted", hits[0]
    return ("several matches" if len(ids) > 1 else "no match"), None


def main():
    from db import connect
    key = GP.api_key()
    if not key:
        print("GOOGLE_PLACES_API_KEY not set")
        return 1
    dry = os.environ.get("DRY_RUN") == "1"
    like = os.environ.get("QUERY_LIKE", "hvac-houston-77002-%")
    out = {"accepted": 0, "merged": 0, "several matches": 0, "no match": 0, "search failed": 0}
    with connect() as con, con.cursor() as cur:
        cur.execute("""select distinct f.firm_id, f.name, f.address, coalesce(f.town, 'Houston')
                       from firms f join agent_run_firms m on m.firm_id = f.firm_id join agent_runs r using (run_id)
                       where r.query_id like %s and f.website_url is null and f.unique_primary_phone is null
                         and f.google_place_id is null order by f.firm_id""", (like,))
        firms = [dict(zip(("firm_id", "name", "address", "town"), row)) for row in cur.fetchall()]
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
                if not dry:
                    cur.execute("""insert into firm_review_queue (candidate_firm_id, source, reason, rung_tried, values_seen, note)
                                   select %s::text, %s::text, %s::text, 'Google lookup by name and town', %s::jsonb, %s::text
                                   where not exists (select 1 from firm_review_queue q where q.candidate_firm_id = %s
                                                     and q.source = 'firm lookup 2026-11-29' and q.status = 'open')""",
                                (firm["firm_id"], "firm lookup 2026-11-29", "several Google place matches"
                                 if outcome == "several matches" else "name-only match",
                                 json.dumps({"search": query, "results": len(places)}),
                                 "Identity not confirmed: not audited until a person links it (Tim, 2026-11-29).", firm["firm_id"]))
                continue
            pid, site = place.get("id"), place.get("websiteUri")
            phone = place.get("nationalPhoneNumber") or place.get("internationalPhoneNumber")
            host = GP.norm_website(site)
            cur.execute("""select firm_id from firms where firm_id <> %s and (google_place_id = %s
                             or (%s::text is not null and public.website_host(website_url) = public.website_host(%s::text))
                             or (%s::text is not null and public.phone_digits(unique_primary_phone) = public.phone_digits(%s::text)))
                           order by (google_place_id = %s::text) desc nulls last, firm_id limit 1""",
                        (firm["firm_id"], pid, site, site, phone, phone, pid))
            row = cur.fetchone()
            if row:
                cur.execute("select address from firms where firm_id = %s", (row[0],))
                taddr = (cur.fetchone() or [None])[0]
                if taddr and re.search(r"\b\d{5}\b", taddr) and not HOUSTON_ZIP.search(taddr):
                    # 2026-11-29 and 2026-12-01: Service Experts Houston was merged into a San Antonio record that
                    # holds the Houston place ID. A firm outside the Houston area is never a merge target here.
                    out["several matches"] += 1
                    print("%s: place %s is held by %s outside Houston (%s) -> review queue" % (firm["firm_id"], pid, row[0], taddr))
                    if not dry:
                        cur.execute("""insert into firm_review_queue (candidate_firm_id, source, reason, rung_tried, values_seen, note)
                                       select %s::text, 'firm lookup', 'conflict on place ID', 'Google lookup by name and town', %s::jsonb, %s::text
                                       where not exists (select 1 from firm_review_queue q where q.candidate_firm_id = %s
                                                         and q.reason = 'conflict on place ID' and q.status = 'open')""",
                                    (firm["firm_id"], json.dumps({"place": pid, "held_by": row[0]}),
                                     "Google place is held by a firm outside the Houston area; not merged.", firm["firm_id"]))
                        con.commit()
                    continue
                target = row[0]
                out["merged"] += 1
                print("%s: same firm as %s (place %s) -> merged" % (firm["firm_id"], target, pid))
                if not dry:
                    cur.execute("update agent_run_firms set firm_id = %s, matched_firm = (select name from firms where firm_id = %s), "
                                "match_status = 'matched' where firm_id = %s", (target, target, firm["firm_id"]))
                    cur.execute("update firms set merged_from = coalesce(merged_from, '[]'::jsonb) || to_jsonb(%s::text), "
                                "google_place_id = coalesce(google_place_id, %s::text) where firm_id = %s", (firm["firm_id"], pid, target))
                    cur.execute("update firms set notes = concat_ws(' ', notes, %s::text) where firm_id = %s",
                                ("Merged into %s by the Google lookup of 2026-11-29; no longer audited." % target, firm["firm_id"]))
            else:
                out["accepted"] += 1
                print("%s: accepted place %s (%s)" % (firm["firm_id"], pid, host or "no website"))
                if not dry:
                    cur.execute("""update firms set google_place_id = %s::text, website_url = %s::text,
                                     unique_primary_phone = %s::text, address = coalesce(address, %s::text),
                                     verification_status = 'verified',
                                     notes = concat_ws(' ', notes, %s::text) where firm_id = %s""",
                                (pid, site, phone, place.get("formattedAddress"),
                                 "Google place found by name and town, 2026-11-29 lookup (Tim's rule).", firm["firm_id"]))
            if not dry:
                con.commit()
        if not dry:
            con.commit()
    print("done: %s" % ", ".join("%s %d" % kv for kv in out.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
