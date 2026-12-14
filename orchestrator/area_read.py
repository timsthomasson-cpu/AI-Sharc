#!/usr/bin/env python3
"""Read the places firms' websites name, without auditing them (RUN_TASK=area_read, Spec v2.24 s.13).

For each firm in a registry written by firm_registry.py, read the same pages an audit reads (home,
service, contact and warranty pages, and up to 10 + 5 service-area pages), extract the places, counties
and ZIPs they name, write <firm_id>__area-read__<timestamp>__places.json, and load the records into
site_extractions. No Items, no grade, no audit row.

A firm whose latest v2.24 place record is less than --stale-days old is skipped, unless firm_ids were
given explicitly. Ordinary request rates: one page at a time, POLITE_DELAY_S apart (Spec s.14).

Usage:
  area_read.py --registry firms.json --out-dir runs/area-read-2026-12-15 [--stale-days 14] [--force]
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.path.join(os.path.dirname(HERE), "harness")


def fresh_firms(cur, firm_ids, stale_days):
    cur.execute("select distinct firm_id from site_extractions where firm_id = any(%s) "
                "and extractor_version like 'area-v2.24%%' and extracted_at > now() - make_interval(days => %s)",
                (firm_ids, stale_days))
    return {r[0] for r in cur.fetchall()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--registry", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--stale-days", type=int, default=14)
    ap.add_argument("--force", action="store_true", help="read every firm in the registry, fresh or not")
    ap.add_argument("--no-load", action="store_true", help="write the files only")
    args = ap.parse_args()

    with open(args.registry, encoding="utf-8") as fh:
        reg = json.load(fh)
    firms = reg.get("firms") or []
    q = reg.get("query") or {}
    out_dir = os.path.abspath(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)

    sys.path.insert(0, HERE)
    skip = set()
    if not args.force and not args.no_load:
        from db import connect
        with connect() as con, con.cursor() as cur:
            skip = fresh_firms(cur, [f["firm_id"] for f in firms], args.stale_days)
        print("%d of %d firms have a place record newer than %d days; skipped" % (len(skip), len(firms),
                                                                                  args.stale_days))

    sys.path.insert(0, HARNESS)
    os.chdir(HARNESS)
    import run_audit as RA  # noqa: E402
    from aisharc_harness.evidence import fetchers as F  # noqa: E402
    RA.AREA_TERMS = q.get("area_terms") or []
    done = no_site = 0
    for i, firm in enumerate(firms, 1):
        if firm["firm_id"] in skip:
            continue
        RA.set_town_context(firm.get("town") or q.get("town") or RA.TOWN, firm.get("town_zip") or q.get("zip") or RA.ZIP)
        RA.CHECKED_AT = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        RA.CHECKED_AT = RA.CHECKED_AT[:-2] + ":" + RA.CHECKED_AT[-2:]
        website = RA.with_scheme(firm.get("website"))
        if website and "facebook.com" in website.lower():
            website = None  # a Facebook page is a Meta listing, not an own website (Spec s.4.1.1)
        notes, pages = [], None
        if website:
            try:
                pages = RA.fetch_firm_pages(firm, website, notes)
            except Exception as exc:  # one firm's failure never stops the run
                notes.append("read failed: %s" % exc)
            F.polite_sleep()
        rec = RA.places_record(firm, pages)
        if not website:
            rec["note"] = "no place data: no website"
            no_site += 1
        stamp = time.strftime("%Y%m%dT%H%M%S%z")
        path = os.path.join(out_dir, "%s__area-read__%s__places.json" % (firm["firm_id"], stamp))
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(rec, fh, indent=2)
        done += 1
        print("%d/%d %s: %s places, %s ZIPs, %d pages%s" % (
            i, len(firms), firm["firm_id"], len(rec.get("sa_places") or []), len(rec.get("sa_zips_explicit") or []),
            rec.get("pages_read") or 0, (" (%s)" % rec["note"]) if rec.get("note") else ""))
    print("read %d firms (%d without a website)" % (done, no_site))

    if args.no_load or not done:
        return 0
    import load_places
    from db import connect
    with connect() as con, con.cursor() as cur:
        result = load_places.load(cur, out_dir, "area-read-%s" % time.strftime("%Y-%m-%d"))
        con.commit()
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
