#!/usr/bin/env python3
"""Load place records (<prefix>__places.json, Spec v2.24 s.13) into public.site_extractions.

One row per file. A record written by an audit is linked to that audit (audit_id, found by the hash of
the audit-data file with the same prefix, which load_audit_bundle() stores as audits.file_hash). A record
written by the area_read task has no audit. A file already loaded (same firm, extractor version and
checked_at) is skipped, so loading a folder twice changes nothing.

Usage:
  load_places.py <run_dir> --run-label <label> [--dry-run]
"""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

COLS = ("firm_id", "run_label", "extractor_version", "extracted_at", "pages_read", "pages_failed",
        "sa_places", "sa_counties", "sa_zips_explicit", "sa_unnamed_extra", "sa_unnamed_wording",
        "sa_source_url", "address_street", "address_city", "address_zip", "address_source", "address_url",
        "addresses", "note", "audit_id")
JSON_COLS = {"sa_places", "sa_counties", "sa_zips_explicit", "addresses"}


def records(run_dir):
    for f in sorted(Path(run_dir).rglob("*__places.json")):
        with open(f, encoding="utf-8") as fh:
            rec = json.load(fh)
        audit_file = f.with_name(f.name[: -len("__places.json")] + "__audit-data.json")
        rec["_audit_hash"] = (hashlib.sha256(audit_file.read_bytes()).hexdigest()
                              if audit_file.exists() else None)
        rec["_file"] = f.name
        yield rec


def row(rec, run_label, audit_id):
    vals = []
    for c in COLS:
        if c == "run_label":
            v = run_label
        elif c == "extracted_at":
            v = rec.get("checked_at")
        elif c == "audit_id":
            v = audit_id
        else:
            v = rec.get(c)
        vals.append(json.dumps(v, ensure_ascii=False) if c in JSON_COLS and v is not None else v)
    return vals


def load(cur, run_dir, run_label):
    n_new = n_skip = n_linked = 0
    for rec in records(run_dir):
        audit_id = None
        if rec["_audit_hash"]:
            cur.execute("select audit_id from audits where file_hash = %s", (rec["_audit_hash"],))
            r = cur.fetchone()
            audit_id = r[0] if r else None
        cur.execute("select 1 from site_extractions where firm_id = %s and extractor_version = %s "
                    "and extracted_at = %s::timestamptz",
                    (rec["firm_id"], rec["extractor_version"], rec.get("checked_at")))
        if cur.fetchone():
            n_skip += 1
            continue
        cur.execute("insert into site_extractions (%s) values (%s)"
                    % (", ".join(COLS), ", ".join("%s::jsonb" if c in JSON_COLS else "%s" for c in COLS)),
                    row(rec, run_label, audit_id))
        n_new += 1
        n_linked += audit_id is not None
    return {"place_records_loaded": n_new, "already_loaded": n_skip, "linked_to_audit": n_linked}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir")
    ap.add_argument("--run-label", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    recs = list(records(args.run_dir))
    if args.dry_run:
        print("dry run: %d place records would be loaded" % len(recs))
        return
    if not recs:
        print("no place records")
        return
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from db import connect
    with connect() as con, con.cursor() as cur:
        result = load(cur, args.run_dir, args.run_label)
        con.commit()
    print(json.dumps(result))


if __name__ == "__main__":
    main()
