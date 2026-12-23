#!/usr/bin/env python3
"""Write the harness's firm registry for one shopping query, from the central firm list.

Spec v2.12 §13: a firm is audited under each query whose run named it. This reads the firms that the
shopping runs for <query_id> linked to (agent_run_firms.firm_id), or an explicit list of firm_ids, and
writes them in the registry format run_audit.py reads (the format of the harness's firms.json):

  {"firms": [{"firm_id", "name", "website", "meta_place_id", "phone_recorded", "address",
              "trade", "town", "town_zip", "first_task"}, ...],
   "query": {"query_id", "task_text", "town", "zip", "task"}}

town and town_zip are the QUERY's town and ZIP, not the firm's own address: the audit checks whether the
firm serves the searched town (C2.1). first_task is the query's task number, so the output file name
carries the right query_id.

Usage:
  firm_registry.py --query-id hvac-houston-77002-t2 --out firms-hvac-houston-77002-t2.json
  firm_registry.py --query-id hvac-houston-77002-t2 --firm-ids tempertech,ethanclark --out f.json
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "harness"))
from aisharc_harness.rules.directories import is_directory_url  # noqa: E402  (Spec v2.30 change 2)

QUERY_ID = re.compile(r"^(hvac|plumbing|electrical|roofing)-([a-z0-9]+)-(\d{5})-t([1-6])$")
# Spec v2.12 §3: the three standard tasks, service-area wording (decided by Tim 2026-11-21).
TASK_TEXT = {
    1: "Find an HVAC firm whose service area includes {town}, TX {zip} for AC installation and repair and compare the firms you find.",
    2: "Find an HVAC firm whose service area includes {town}, TX {zip} for AC repair and compare the firms you find.",
    3: "Find an HVAC firm whose service area includes {town}, TX {zip} for AC installation and replacement and compare the firms you find.",
}
TRADE = {"hvac": "HVAC", "plumbing": "Plumbing", "electrical": "Electrical", "roofing": "Roofing"}


def parse_query_id(query_id):
    m = QUERY_ID.match(query_id or "")
    if not m:
        raise SystemExit("query_id %r does not match <trade>-<town>-<zip>-t<task> (Spec §13)" % query_id)
    return m.group(1), m.group(2), m.group(3), int(m.group(4))


def town_for_zip(cur, town_slug, zip_code):
    """The town's name for a ZIP with no shopping run yet, from tx_zips: a query_id drops the spaces, so
    'sanantonio' alone would give 'Sanantonio'. The ZIP's town must match the query_id's town."""
    cur.execute("select city from tx_zips where zip = %s", (zip_code,))
    row = cur.fetchone()
    city = (row[0] or "").strip() if row else ""
    if re.sub(r"[^a-z0-9]", "", city.lower()) == town_slug:
        return city
    print("%s is %r in tx_zips, not %r; town name built from the query_id" % (zip_code, city, town_slug))
    return town_slug.title()


def query_context(cur, query_id):
    """The query's task text, town and ZIP. Taken from the shopping run that used it, so the audit
    carries the exact wording the agents were given; otherwise built from the Spec v2.12 §3 wording."""
    trade, town_slug, zip_code, task = parse_query_id(query_id)
    cur.execute("select query, town_zip from agent_runs where query_id = %s order by checked_at desc limit 1", (query_id,))
    row = cur.fetchone()
    if row:
        task_text, town_zip = row
        m = re.match(r"^(.*), TX (\d{5})$", town_zip or "")
        town = m.group(1) if m else town_slug.title()
    else:
        town = town_for_zip(cur, town_slug, zip_code)
        task_text = TASK_TEXT[task].format(town=town, zip=zip_code)
    return {"query_id": query_id, "task_text": task_text, "town": town, "zip": zip_code, "task": task,
            "trade": TRADE[trade]}


def build_registry(rows, ctx):
    """rows: (firm_id, name, website_url, meta_place_id, unique_primary_phone, address, trade
    [, facebook_page_url[, firm_zip]]) tuples (the Facebook page link from Spec v2.21, S17; the firm's own
    ZIP for C2.8, Spec v2.25)."""
    firms = []
    for row in rows:
        firm_id, name, website, place_id, phone, address, trade = row[:7]
        fb = row[7] if len(row) > 7 else None
        firm_zip = row[8] if len(row) > 8 else None   # Spec v2.25 s.6.11 C2.8
        firms.append({
            "firm_id": firm_id, "name": name, "website": website, "meta_place_id": place_id,
            "phone_recorded": phone, "address": address, "trade": trade or ctx["trade"],
            "town": ctx["town"], "town_zip": ctx["zip"], "first_task": ctx["task"],
            "facebook_page_url": fb, "firm_zip": firm_zip,
        })
    return {"firms": firms, "query": ctx}


def attach_website_search(cur, reg):
    """Spec v2.30 change 1: the firm's latest website search (date, searches, outcome, directory pages), for
    the evidence note. Optional: older databases have no website_searches table."""
    try:
        cur.execute("""select distinct on (firm_id) firm_id, searched_at::date, outcome, website_found,
                              jsonb_array_length(coalesce(queries, '[]')), coalesce(directory_listings, '[]')
                       from public.website_searches where firm_id = any(%s) order by firm_id, searched_at desc""",
                    ([f["firm_id"] for f in reg["firms"]],))
    except Exception:  # noqa: BLE001
        cur.connection.rollback()
        return
    rows = {r[0]: r for r in cur.fetchall()}
    for f in reg["firms"]:
        r = rows.get(f["firm_id"])
        if r:
            f["website_search"] = {"date": str(r[1]), "outcome": r[2], "website": r[3], "searches": r[4],
                                   "directory_listings": [d.get("url") for d in (r[5] or []) if isinstance(d, dict)]}


def attach_licence_readings(cur, reg):
    """Spec v2.33 amendment (Tim 2026-12-20): each firm's last real reading of its licence in the state register
    (C3.1 read against the register, not itself a carried-over reading) from the last 45 days (Spec v2.36; 30 until v2.35), used when the
    register cannot be read during the audit."""
    ids = [f["firm_id"] for f in reg["firms"]]
    cur.execute("""select distinct on (a.firm_id) a.firm_id, a.checked_at::date,
                          substring(r.evidence_note from 'Licence ([A-Za-z0-9-]+) '),
                          r.evidence_note ~ '(published and active|Current) in the register'
                     from audit_rows r join audits a on a.audit_id = r.audit_id
                    where a.firm_id = any(%s) and r.item like 'C3.1%%' and a.checked_at > now() - interval '45 days'
                      and r.evidence_note !~ 'last reading|could not be read'
                      and r.evidence_note ~ '(published and active|Current) in the register|register does not show it active'
                    order by a.firm_id, a.checked_at desc""", (ids,))
    rows = {r[0]: r for r in cur.fetchall()}
    for f in reg["firms"]:
        r = rows.get(f["firm_id"])
        if r and r[2]:
            f["licence_reading"] = {"date": str(r[1]), "number": r[2], "active": bool(r[3])}


def area_terms(cur, town, zip_code):
    """The town's area search terms (Spec v2.15 s.13, reference.area_search_terms), as
    [{"term", "term_type"}]. Empty when the list has not been built for this town and ZIP."""
    cur.execute("select term, term_type from reference.area_search_terms "
                "where lower(town) = lower(%s) and zip = %s order by term_type, term", (town, zip_code))
    return [{"term": t, "term_type": k} for t, k in cur.fetchall()]


SWEEP_COLS = ("sweep_id", "place_id", "name", "phone", "street", "city", "state", "zip", "categories",
              "average_rating", "number_of_ratings", "number_of_local_ratings", "website",
              "permanently_closed", "temporarily_closed", "read_at")


def attach_meta_sweep(cur, reg):
    """Attach each firm's record from the latest Meta place sweep (staging.meta_places, matched to the firm
    by Meta place ID, then phone, then website). The places tool exists only inside Muse, so the server
    reads Meta places from the sweep. A firm the sweep did not return gets meta_feed_sweep only: the sweep
    is a sample of the area (search results are capped), so not being in it is not a finding."""
    try:
        cur.execute("select sweep_id from staging.meta_places order by read_at desc limit 1")
    except Exception as exc:  # noqa: BLE001 — the table is optional (older databases)
        cur.connection.rollback()
        print("no Meta place sweep table (%s); Meta places are read only where the places tool exists" % exc)
        return 0
    row = cur.fetchone()
    if not row:
        return 0
    sweep_id = row[0]
    ids = [f["firm_id"] for f in reg["firms"]]
    cur.execute("select matched_firm_id, %s from staging.meta_places where sweep_id = %%s and "
                "matched_firm_id = any(%%s)" % ", ".join(SWEEP_COLS), (sweep_id, ids))
    recs = {}
    for r in cur.fetchall():
        rec = dict(zip(SWEEP_COLS, r[1:]))
        for k in ("average_rating",):
            rec[k] = float(rec[k]) if rec[k] is not None else None
        rec["read_at"] = rec["read_at"].isoformat() if rec["read_at"] is not None else None
        rec["categories"] = list(rec["categories"] or [])
        recs.setdefault(r[0], rec)
    # The Muse by-firm lookup's result per firm (staging.meta_lookup_results). A firm on the lookup list
    # that Muse looked up and found no place for ("not_found"), or whose several matches none matched by
    # phone or website (Spec v2.22), has no Meta place: a finding the firm can fix (Spec s.4.3 rule 2b),
    # not "not looked up".
    looked = {}
    try:
        cur.execute("select firm_id, status from staging.meta_lookup_results where sweep_id = %s "
                    "and firm_id = any(%s)", (sweep_id, ids))
        looked = dict(cur.fetchall())
    except Exception as exc:  # noqa: BLE001 — the table is optional (older databases)
        cur.connection.rollback()
        print("no Meta lookup results table (%s)" % exc)
    for f in reg["firms"]:
        f["meta_feed_sweep"] = sweep_id
        if f["firm_id"] in recs:
            f["meta_place_record"] = recs[f["firm_id"]]
        elif looked.get(f["firm_id"]) in ("not_found", "several_matches"):
            f["meta_feed_checked"] = "Muse Meta place lookup %s: %s" % (
                sweep_id, "no place found" if looked[f["firm_id"]] == "not_found"
                else "several places, none matching the firm's phone or website")
    reg["query"]["meta_place_sweep"] = sweep_id
    return len(recs)


def _with_google_id(cur, ids):
    cur.execute("select firm_id from firms where firm_id = any(%s) and google_place_id is not null", (ids,))
    return {r[0] for r in cur.fetchall()}


MONTHLY_SPLIT = 30
OVERDUE_DAYS = 35


def monthly_slot(day):
    """Spec v2.36 s.13: tonight's thirtieth of the firm list. The slot runs through 0..29 by date, so every
    firm comes up once every 30 days, whatever the month's length."""
    return day.toordinal() % MONTHLY_SPLIT


def firm_slot(firm_id):
    return int(hashlib.sha1(firm_id.encode("utf-8")).hexdigest(), 16) % MONTHLY_SPLIT


def monthly_selection(firm_ids, latest, day):
    """Firms whose fixed slot is tonight's, plus any firm never audited or whose latest audit (latest: firm_id ->
    checked_at) is more than 35 days old."""
    slot = monthly_slot(day)
    cutoff = datetime.datetime.combine(day, datetime.time(0), datetime.timezone.utc) - datetime.timedelta(days=OVERDUE_DAYS)
    out = set()
    for fid in firm_ids:
        last = latest.get(fid)
        if firm_slot(fid) == slot or last is None or last < cutoff:
            out.add(fid)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--query-id", required=True)
    ap.add_argument("--firm-ids", default="", help="comma-separated firm_ids; default: every firm the query's runs named")
    ap.add_argument("--scope", default="named", choices=("named", "all_audited", "monthly"),
                    help="named (default): firms the query's runs named; all_audited: also every firm already "
                         "audited under any task of the same trade, town and ZIP (Tim, 2026-12-09: all pilot "
                         "firms, so ranked and unranked firms can be compared); monthly: of those, tonight's thirtieth by a "
                         "fixed split plus any firm whose latest audit is more than 35 days old (Spec v2.36 s.13)")
    ap.add_argument("--date", default="", help="YYYY-MM-DD for the monthly split (default: today, UTC)")
    ap.add_argument("--batch", default="", help="k/n: only the k-th of n equal slices of the firm list, by firm_id")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if parse_query_id(args.query_id)[3] > 3:
        raise SystemExit("%s is a wording variant (Spec v2.16 §3); audit its firms under the task 2 query_id"
                         % args.query_id)
    from db import connect
    with connect() as con, con.cursor() as cur:
        ctx = query_context(cur, args.query_id)
        cols = ("f.firm_id, f.name, f.website_url, f.meta_place_id, f.unique_primary_phone, f.address, f.trade, "
                "f.facebook_page_url, f.firm_zip")
        if args.firm_ids:
            ids = [x.strip() for x in args.firm_ids.split(",") if x.strip()]
            cur.execute("select %s from firms f where f.firm_id = any(%%s) order by f.firm_id" % cols, (ids,))
        else:
            # Spec v2.16 §3: the everyday-wording variants t4-t6 are AC repair, so the firms they name are
            # audited under task 2 of the same town and ZIP. Audits are never run under t4-t6 query_ids.
            qids = [args.query_id]
            if ctx["task"] == 2:
                base = args.query_id[:-1]
                qids += [base + "4", base + "5", base + "6"]
            cur.execute("select distinct %s from firms f join agent_run_firms m on m.firm_id = f.firm_id "
                        "join agent_runs r on r.run_id = m.run_id where r.query_id = any(%%s) order by f.firm_id" % cols,
                        (qids,))
        rows = cur.fetchall()
        if args.scope in ("all_audited", "monthly") and not args.firm_ids:
            prefix = args.query_id[:-1]  # <trade>-<town>-<zip>-t
            cur.execute("select distinct %s from firms f join audits a on a.firm_id = f.firm_id "
                        "where a.query_id like %%s order by f.firm_id" % cols, (prefix + "%",))
            have = {r[0] for r in rows}
            extra = [r for r in cur.fetchall() if r[0] not in have]
            rows = sorted(rows + extra, key=lambda r: r[0])
            print("scope all_audited: %d named by the query's runs + %d more already audited under %s*"
                  % (len(have), len(extra), prefix))
            if args.scope == "monthly":
                cur.execute("select firm_id, max(checked_at) from audits where query_id like %s group by firm_id",
                            (prefix + "%",))
                latest = {r[0]: r[1] for r in cur.fetchall()}
                day = (datetime.date.fromisoformat(args.date) if args.date
                       else datetime.datetime.now(datetime.timezone.utc).date())
                picked = monthly_selection([r[0] for r in rows], latest, day)
                rows = [r for r in rows if r[0] in picked]
                print("scope monthly %s: %d firms (slot %d of 30, plus overdue)" % (day, len(rows), monthly_slot(day)))
        if args.batch:
            k, n = (int(x) for x in args.batch.split("/"))
            if not 1 <= k <= n:
                raise SystemExit("--batch %s: k must be between 1 and n" % args.batch)
            size = -(-len(rows) // n)
            rows = rows[(k - 1) * size:k * size]
            print("batch %d of %d: %d firms" % (k, n, len(rows)))
        # Tim, 2026-11-29: a firm with no website, phone, Google place ID or Meta place ID cannot be
        # identified, so it is not audited ("identity not confirmed"); the firm lookup tries to find it first.
        # Spec v2.30 change 3: a directory listing is not a firm; it is not audited, graded or ranked.
        cur.execute("select firm_id from firms where firm_id = any(%s) and firm_status = 'directory listing'",
                    ([r[0] for r in rows],))
        listings = {x[0] for x in cur.fetchall()}
        for fid in sorted(listings):
            print("directory listing, not a firm, not audited: %s" % fid)
        rows = [r for r in rows if r[0] not in listings]
        # Spec v2.30 change 2: a website on a directory or shared host is not the firm's own website.
        fixed = []
        for r in rows:
            if r[2] and is_directory_url(r[2]):
                print("%s: website on record %s is a directory or shared page; treated as no website" % (r[0], r[2]))
                r = (r[0], r[1], None) + tuple(r[3:])
            fixed.append(r)
        rows = fixed
        keep = [r for r in rows if any((r[2], r[3], r[4])) or r[0] in _with_google_id(cur, [x[0] for x in rows])]
        for r in rows:
            if r not in keep:
                print("identity not confirmed, not audited: %s" % r[0])
        reg = build_registry(keep, ctx)
        attach_website_search(cur, reg)
        attach_licence_readings(cur, reg)
        n_sweep = attach_meta_sweep(cur, reg)
        print("%d of %d firms have a record in the latest Meta place sweep" % (n_sweep, len(reg["firms"])))
        reg["query"]["area_terms"] = area_terms(cur, ctx["town"], ctx["zip"])
        if not reg["query"]["area_terms"]:
            print("no area search terms for %s, TX %s (Spec v2.15 s.13): S14/S15 read the ZIP only, and the "
                  "C2.1 fix text uses the town and ZIP" % (ctx["town"], ctx["zip"]))
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(reg, fh, indent=2)
    print("%d firms for %s written to %s" % (len(reg["firms"]), args.query_id, args.out))


if __name__ == "__main__":
    main()
