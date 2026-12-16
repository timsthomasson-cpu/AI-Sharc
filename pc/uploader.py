"""Upload PC reader page reads to the test database (added 2026-12-16).

The laptop has no database login. Each read goes to the Supabase function
pc-reads-upload with the upload key in upload.cfg (in this folder, two lines:
the function URL, then the key). The key is set up by Claude; never share it.

Every read that reaches the database is listed in the run's uploaded.txt, so a
run can be uploaded again later (after a network failure) without sending
pages twice:  py -3.13 uploader.py runs\\pc-2026-12-16-0745
"""
import csv
import json
import os
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, "upload.cfg")


def config():
    """(url, key) from upload.cfg, or None when uploads are not set up."""
    if not os.path.exists(CFG):
        return None
    with open(CFG, encoding="utf-8") as fh:
        lines = [l.strip() for l in fh if l.strip() and not l.startswith("#")]
    return (lines[0], lines[1]) if len(lines) >= 2 else None


def host_of(url):
    import urllib.parse
    h = (urllib.parse.urlsplit(url or "").hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def payload(row, html):
    """The pc_page_reads fields for one reads.csv row."""
    return {
        "run_label": row["run_label"], "firm_id": row.get("firm_id") or None,
        "requested_url": row["url"], "final_url": row.get("final_url") or None,
        "url_host": host_of(row["url"]), "page_role": row.get("role") or None,
        "read_at": row["read_at"], "http_status": int(row["status"]) if row.get("status") else None,
        "error_code": row.get("error_code") or None, "error_text": row.get("error") or None,
        "text_chars": int(row["text_chars"]) if row.get("text_chars") else None,
        "sha256": row.get("sha256") or None, "html": html,
    }


def send(cfg, body, timeout=60):
    """True when the database accepted the read."""
    url, key = cfg
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "x-upload-key": key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print("  upload failed for %s: %s" % (body.get("requested_url"), str(exc)[:200]))
        return False


def done_set(run_dir):
    p = os.path.join(run_dir, "uploaded.txt")
    if not os.path.exists(p):
        return set()
    with open(p, encoding="utf-8") as fh:
        return {l.rstrip("\n") for l in fh if l.strip()}


def mark_done(run_dir, url):
    with open(os.path.join(run_dir, "uploaded.txt"), "a", encoding="utf-8") as fh:
        fh.write(url + "\n")


def upload_row(cfg, run_dir, row):
    """Upload one reads.csv row (with its saved page) unless already uploaded."""
    if row["url"] in done_set(run_dir):
        return True
    html = None
    if row.get("file"):
        with open(os.path.join(run_dir, "pages", row["file"]), encoding="utf-8", errors="replace") as fh:
            html = fh.read()
    ok = send(cfg, payload(row, html))
    if ok:
        mark_done(run_dir, row["url"])
    return ok


def upload_run(run_dir):
    cfg = config()
    if not cfg:
        print("upload.cfg not found: nothing uploaded")
        return 1
    with open(os.path.join(run_dir, "reads.csv"), encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    sent = sum(1 for r in rows if upload_row(cfg, run_dir, r))
    print("uploaded %d of %d reads from %s" % (sent, len(rows), run_dir))
    return 0 if sent == len(rows) else 2


if __name__ == "__main__":
    sys.exit(upload_run(sys.argv[1]))
