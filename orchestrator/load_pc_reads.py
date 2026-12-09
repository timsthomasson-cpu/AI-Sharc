#!/usr/bin/env python3
"""Load a PC reader run (pc/pc_reader.py output) into public.pc_page_reads.

Usage: load_pc_reads.py <run folder>   (the folder holds reads.csv and pages/)
Settings: DATABASE_URL. Re-loading the same run replaces its rows (unique run_label + requested_url).
"""
import csv
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "harness"))

from aisharc_harness.evidence.second_network import host_of  # noqa: E402


def rows(folder):
    with open(os.path.join(folder, "reads.csv"), encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            html = None
            if r.get("file"):
                with open(os.path.join(folder, "pages", r["file"]), encoding="utf-8", errors="replace") as p:
                    html = p.read()
            yield {
                "run_label": r["run_label"], "firm_id": r["firm_id"] or None,
                "requested_url": r["url"], "final_url": r.get("final_url") or None,
                "url_host": host_of(r["url"]), "page_role": r.get("role") or None,
                "read_at": r["read_at"], "http_status": int(r["status"]) if r.get("status") else None,
                "error_code": r.get("error_code") or None, "error_text": (r.get("error") or None),
                "text_chars": int(r["text_chars"]) if r.get("text_chars") else None,
                "sha256": hashlib.sha256(html.encode("utf-8")).hexdigest() if html else None,
                "html": html,
            }


def main(folder):
    import db
    cols = ["run_label", "firm_id", "requested_url", "final_url", "url_host", "page_role", "read_at",
            "http_status", "error_code", "error_text", "text_chars", "sha256", "html"]
    n = 0
    with db.connect() as con, con.cursor() as cur:
        cur.execute("select firm_id from public.firms")
        known = {r[0] for r in cur.fetchall()}
        for r in rows(folder):
            if r["firm_id"] not in known:
                r["firm_id"] = None
            cur.execute(
                "insert into public.pc_page_reads (%s) values (%s) "
                "on conflict (run_label, requested_url) do update set %s"
                % (", ".join(cols), ", ".join(["%s"] * len(cols)),
                   ", ".join("%s = excluded.%s" % (c, c) for c in cols[1:])),
                [r[c] for c in cols])
            n += 1
        con.commit()
    print("%d PC reads loaded from %s" % (n, folder))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
