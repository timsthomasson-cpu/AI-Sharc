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
  3. Spec v2.29 (Tim 2026-12-17): nothing goes to the review queue. Several matching results are settled as
     for Google listings (v2.27): the one with the most reviews. No match: the firm stays without identity
     and is not audited ("identity not confirmed"). A place held by a firm outside the Houston area is not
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


TODAY = __import__("datetime").date.today().isoformat()


def classify(firm, places):
    hits = [p for p in places
            if name_matches(firm["name"], GP._place_name(p)) and location_ok(p.get("formattedAddress"), firm["address"])]
    ids = list(dict.fromkeys(p.get("id") for p in hits if p.get("id")))
    if len(ids) == 1:
        return "accepted", hits[0]
    if len(ids) > 1:
        # Spec v2.29: settled as for Google listings (v2.27 s.13 rule 1), most reviews.
        return "accepted", max(hits, key=lambda p: p.get("userRatingCount") or 0)
    return "no match", None


def holder(cur, firm, pid, site, phone):
    """Spec v2.32 change 3: the record the accepted listing belongs to, if any. Returns (row, clash).
    The same Google place ID merges whatever the name (one listing is one business). A website, then a phone,
    merges only when the names agree (normalised name or alias); a phone shared by differently named firms or
    flagged 'listings disagree' never decides. A website or phone held by a differently named firm is a clash:
    not merged and not written. Alphabetical order never decides."""
    cur.execute("select firm_id from firms where firm_id <> %s and google_place_id = %s limit 1", (firm["firm_id"], pid))
    r = cur.fetchone()
    if r:
        return r, None
    name_ok = """(public.normalise_firm_name(f.name) = public.normalise_firm_name(%s)
                   or replace(public.normalise_firm_name(f.name), ' ', '') = any(public.firm_name_aliases(%s)))"""
    if site:
        cur.execute("select f.firm_id, " + name_ok + " from firms f where f.firm_id <> %s and f.website_url is not null "
                    "and coalesce(f.notes, '') !~ 'Merged into [a-z0-9-]+' "
                    "and public.website_host(f.website_url) = public.website_host(%s::text) order by 2 desc, f.firm_id",
                    (firm["name"], firm["name"], firm["firm_id"], site))
        rows = cur.fetchall()
        same = [x for x in rows if x[1]]
        if len(same) == 1:
            return (same[0][0],), None
        if rows:
            return None, "website %s is held by %s with a different name" % (site, rows[0][0])
    ph = norm_phone(phone) if phone else None
    if ph:
        cur.execute("select distinct f.firm_id, " + name_ok + ", f.phone_check is not null from firms f "
                    "left join firm_phones p on p.firm_id = f.firm_id where f.firm_id <> %s "
                    "and coalesce(f.notes, '') !~ 'Merged into [a-z0-9-]+' "
                    "and (public.phone_digits(f.unique_primary_phone) = %s or p.phone = %s)",
                    (firm["name"], firm["name"], firm["firm_id"], ph, ph))
        rows = cur.fetchall()
        same = [x for x in rows if x[1] and not x[2]]
        if rows and len(same) == len(rows) == 1:
            return (same[0][0],), None
        if rows:
            return None, "phone %s is held by %s (shared or with a different name)" % (ph, ", ".join(sorted(x[0] for x in rows)))
    return None, None


def main():
    from db import connect
    key = GP.api_key()
    if not key:
        print("GOOGLE_PLACES_API_KEY not set")
        return 1
    dry = os.environ.get("DRY_RUN") == "1"
    like = os.environ.get("QUERY_LIKE", "hvac-houston-77002-%")
    out = {"accepted": 0, "merged": 0, "held outside Houston": 0, "held by another firm": 0, "no match": 0, "search failed": 0}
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
                continue
            pid, site = place.get("id"), place.get("websiteUri")
            phone = place.get("nationalPhoneNumber") or place.get("internationalPhoneNumber")
            host = GP.norm_website(site)
            row, clash = holder(cur, firm, pid, site, phone)
            if clash:
                out["held by another firm"] += 1
                print("%s: %s -> not merged (Spec v2.32), identity not confirmed" % (firm["firm_id"], clash))
                continue
            if row:
                cur.execute("select address from firms where firm_id = %s", (row[0],))
                taddr = (cur.fetchone() or [None])[0]
                if taddr and re.search(r"\b\d{5}\b", taddr) and not HOUSTON_ZIP.search(taddr):
                    # 2026-11-29 and 2026-12-01: Service Experts Houston was merged into a San Antonio record that
                    # holds the Houston place ID. A firm outside the Houston area is never a merge target here.
                    out["held outside Houston"] += 1
                    print("%s: place %s is held by %s outside Houston (%s) -> not merged, identity not confirmed" % (firm["firm_id"], pid, row[0], taddr))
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
