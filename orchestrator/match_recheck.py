#!/usr/bin/env python3
"""Spec v2.32 change 5: one-time re-check of phone-matched agent mentions and Google-lookup merges under the
shared-phone rules (RUN_TASK=match_recheck). Tim 2026-12-20: "show me the list" -- this writes NOTHING.

1. Mentions: every linked agent mention is matched again with match_agent_mention() (v2.32);
   those that would now go elsewhere, or stay unlinked, are listed.
2. Merges: every record merged by the Google lookup ('Merged into X by the Google lookup') is looked up again
   (Places text search, firm_lookup.classify) and judged by firm_lookup.holder() (v2.32): same Google place ID
   stands; a website or phone match with different names is listed as 'would not merge'.
Each line starts with "RECHECK " followed by JSON.

Spec v2.34 (Tim 2026-12-21): with RUN_NAME_RULE=v2.34 the session uses the soft TF-IDF name score
(aisharc.name_rule) before the rule is switched on for everyone, and unlinked mentions that would now link are listed too.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "harness"))


def mentions(cur, include_unlinked=False):
    """One call per distinct (name, phone, website, area, firm), so no single statement runs long."""
    cur.execute("""select a.name_as_given, a.phone_as_given, a.website_as_given, r.town_zip, split_part(r.query_id, '-', 1),
                          a.firm_id, f.name, count(*), min(a.run_id)
                     from agent_run_firms a join agent_runs r using (run_id) left join firms f on f.firm_id = a.firm_id
                    where (a.firm_id is not null or %s) and coalesce(a.name_as_given, '') <> ''
                    group by 1, 2, 3, 4, 5, 6, 7""", (include_unlinked,))
    out = []
    for name, phone, site, tz, trade, cur_fid, cur_name, n, run in cur.fetchall():
        cur.execute("select firm_id, status, rung from public.match_agent_mention(%s, %s, %s, null, %s, %s)",
                    (name, phone, site, tz, trade))
        new_fid, status, rung = cur.fetchone()
        if new_fid != cur_fid:
            out.append({"kind": "mention", "agent_name": name, "agent_phone": phone, "agent_website": site,
                        "mentions": n, "first_run": run, "now": cur_fid, "now_name": cur_name, "would_be": new_fid,
                        "would_be_status": status, "would_be_rung": rung})
    return out


def merges(cur, key):
    import firm_area as FA
    import firm_lookup as FL
    from aisharc_harness.evidence import google_places as GP
    cur.execute("""select f.firm_id, f.name, f.address, coalesce(f.town, 'Houston'),
                          substring(f.notes from 'Merged into ([a-z0-9-]+) by the Google lookup'), t.name
                     from firms f join firms t on t.firm_id = substring(f.notes from 'Merged into ([a-z0-9-]+) by the Google lookup')
                    where f.notes ~ 'Merged into [a-z0-9-]+ by the Google lookup' order by f.firm_id""")
    out = []
    for fid, name, addr, town, tgt, tgt_name in cur.fetchall():
        firm = {"firm_id": fid, "name": name, "address": addr, "town": town}
        FA.attach(cur, [firm])
        ok, places, reason = GP.text_search("%s, %s, TX" % (name, town), key)
        if not ok:
            out.append({"kind": "merge", "firm_id": fid, "name": name, "now": tgt, "now_name": tgt_name,
                        "verdict": "search failed: %s" % reason})
            continue
        outcome, place = FL.classify(firm, places)
        if outcome != "accepted":
            out.append({"kind": "merge", "firm_id": fid, "name": name, "now": tgt, "now_name": tgt_name,
                        "verdict": "Google lookup no longer finds a single listing (%s)" % outcome})
            continue
        pid, site = place.get("id"), place.get("websiteUri")
        phone = place.get("nationalPhoneNumber") or place.get("internationalPhoneNumber")
        cur.execute("select google_place_id from firms where firm_id = %s", (tgt,))
        tgt_pid = (cur.fetchone() or [None])[0]
        row, clash, scores = FL.holder(cur, firm, pid, site, phone, place.get("formattedAddress"))
        tgt_score = next(("%d%% (%s)" % (c, w) for c, f2, w in scores if f2 == tgt), None)
        if row and row[0] == tgt:
            verdict = "stands: %s" % tgt_score
        elif row:
            verdict = "would merge into %s instead; current target %s" % (row[0], tgt_score)
        else:
            verdict = "would NOT merge: %s" % (clash or "no record holds the listing's place, website or phone")
            if tgt_score:
                verdict += "; current target %s" % tgt_score
        out.append({"kind": "merge", "firm_id": fid, "name": name, "now": tgt, "now_name": tgt_name,
                    "verdict": verdict, "listing_website": site})
    return out


def main():
    from db import connect
    from aisharc_harness.evidence import google_places as GP
    key = GP.api_key()
    rule = os.environ.get("RUN_NAME_RULE", "").strip()
    with connect() as con, con.cursor() as cur:
        if rule:
            cur.execute("select set_config('aisharc.name_rule', %s, false)", (rule,))
            print("name rule for this re-check: %s" % rule)
        rows = mentions(cur, include_unlinked=bool(rule))
        if key:
            rows += merges(cur, key)
        else:
            print("GOOGLE_PLACES_API_KEY not set: merges not re-checked")
        con.rollback()   # writes nothing
    for r in rows:
        print("RECHECK " + json.dumps(r))
    print("done: %d mentions would change, %d merges listed" % (
        sum(1 for r in rows if r["kind"] == "mention"), sum(1 for r in rows if r["kind"] == "merge")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
