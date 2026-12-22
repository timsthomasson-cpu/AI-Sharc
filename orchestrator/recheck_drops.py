#!/usr/bin/env python3
"""Re-read a firm whose new audit drops sharply before it is loaded (Spec v2.35 amendment, Tim 2026-12-22).

Runs between run_query.py and load_results.py. For each firm audited in <out_dir>, the new total is compared
with the firm's current official audit for the same query from the last 45 days (audit_summary). When both
audits are readable (graded, website readable, not unverified) and the new total is DROP_POINTS or more lower,
the firm's output is moved to <out_dir>-first-read and the firm is audited once more. The second audit is the one loaded,
whatever it shows: a drop it repeats is real (for example a site that changed), a drop it does not repeat
was a bad read. Each case is printed.

Why: on 21 Dec 2026 two Houston firms fell from B to D on reads that came back nearly empty (an expired
domain read as a website; a website name read as "JM"). A drop that large is checked before it is shown.

Usage: recheck_drops.py --registry firms-<query_id>.json --out-dir <out_dir> --query-id <query_id>
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DROP_POINTS = 20          # a sharp drop: 20 points or more
WINDOW_DAYS = 45          # the previous audit must be this recent (Spec v2.36 draft carry-over window)


def new_results(out_dir):
    """{firm_id: summary dict} from <out_dir>/<firm_id>/*__summary.json (newest per firm)."""
    out = {}
    for path in glob.glob(os.path.join(out_dir, "*", "*__summary.json")):
        fid = os.path.basename(os.path.dirname(path))
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        if fid not in out or path > out[fid][0]:
            out[fid] = (path, data)
    return {fid: data for fid, (_, data) in out.items()}


def readable(summary):
    return (not summary.get("unverified") and not summary.get("no_readable_website")
            and not summary.get("website_unreadable") and summary.get("grade"))


def previous_totals(firm_ids, query_id):
    """{firm_id: total_points} of the current official, readable audit within WINDOW_DAYS."""
    if not firm_ids:
        return {}
    from db import connect
    with connect() as con, con.cursor() as cur:
        cur.execute(
            "select firm_id, total_points from public.audit_summary "
            "where current_official and query_id = %s and firm_id = any(%s) and access_status = 'readable' "
            "and checked_at > now() - (%s || ' days')::interval and total_points is not null",
            (query_id, list(firm_ids), str(WINDOW_DAYS)))
        return {fid: int(total) for fid, total in cur.fetchall()}


def sharp_drops(new, prev):
    drops = []
    for fid, summary in sorted(new.items()):
        if fid in prev and readable(summary) and summary.get("total_points") is not None:
            if prev[fid] - int(summary["total_points"]) >= DROP_POINTS:
                drops.append((fid, prev[fid], int(summary["total_points"])))
    return drops


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--registry", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--query-id", required=True)
    args = ap.parse_args()

    new = new_results(args.out_dir)
    try:
        prev = previous_totals(set(new), args.query_id)
    except Exception as exc:  # noqa: BLE001 — the audits still load; the check is reported as not done
        print("re-read check not done (database not reachable): %s" % str(exc)[:200])
        return 0
    drops = sharp_drops(new, prev)
    if not drops:
        print("re-read check: no sharp drops (%d firms compared)" % len(prev))
        return 0
    print("re-read check: %d firm(s) dropped %d points or more; audited again: %s"
          % (len(drops), DROP_POINTS, ", ".join("%s %d->%d" % d for d in drops)))
    with open(args.registry, encoding="utf-8") as fh:
        reg = json.load(fh)
    ids = {d[0] for d in drops}
    reg["firms"] = [f for f in reg["firms"] if f["firm_id"] in ids]
    sub_registry = args.registry.replace(".json", "-reread.json")
    with open(sub_registry, "w", encoding="utf-8") as fh:
        json.dump(reg, fh)
    # Outside out_dir: the loader reads every audit file under out_dir.
    set_aside = os.path.normpath(args.out_dir) + "-first-read"
    os.makedirs(set_aside, exist_ok=True)
    for fid in ids:
        src = os.path.join(args.out_dir, fid)
        dst = os.path.join(set_aside, fid)
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        shutil.move(src, dst)
    code = subprocess.call([sys.executable, os.path.join(HERE, "run_query.py"), "--registry", sub_registry,
                            "--out-dir", args.out_dir, "--resume"], cwd=HERE)
    if code != 0:
        print("re-read run failed (exit %d); putting the first reads back" % code)
        for fid in ids:
            if not os.path.isdir(os.path.join(args.out_dir, fid)):
                shutil.move(os.path.join(set_aside, fid), os.path.join(args.out_dir, fid))
        return 0
    again = new_results(args.out_dir)
    for fid, before, first in drops:
        second = again.get(fid, {}).get("total_points")
        verdict = ("drop confirmed" if second is not None and before - int(second) >= DROP_POINTS
                   else "first read not repeated")
        print("  %s: previous %d, first read %d, second read %s — %s; the second read is loaded"
              % (fid, before, first, second, verdict))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    sys.exit(main())
