"""AI Sharc - second-network reader for Tim's computer (added 2026-12-09).

Reads the firm websites the audit server (Railway) could not read, with
Playwright, so the audit can use what a normal browser on a home network
sees. For each firm in jobs.tsv (firm_id <TAB> website URL):

  * the homepage, then up to MAX_LINKS same-site links from it (service,
    area, install, repair, about, financing, warranty, contact, privacy and
    terms pages first), one ordinary page load each, PAGE_DELAY_S apart;
  * robots.txt, sitemap.xml and llms.txt;
  * robots.txt "User-agent: *" Disallow rules are respected.

No logins, no forms, nothing clicked. A block or CAPTCHA page is recorded as
BLOCKED and the firm is left there. Output: runs\\<run label>\\reads.csv and
runs\\<run label>\\pages\\*.html. When upload.cfg is present (16 Dec 2026), the run
is then uploaded to the test database through uploader.py; reads that fail to
upload are retried on the next run.

Run:  py -3 pc_reader.py               (reads jobs.tsv in this folder)
"""
import csv
import hashlib
import os
import re
import sys
import time
import urllib.parse
import urllib.robotparser
from datetime import datetime

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_LINKS = 15
PAGE_DELAY_S = 1.5
FIRM_DELAY_S = 2
TIMEOUT_MS = 45000
KEYWORDS = re.compile(r"area|serve|serving|location|cities|install|replac|repair|about|financ|rebate|"
                      r"insur|warrant|guarantee|licen|estimate|quote|contact|privacy|terms|policy|"
                      r"maintenance|service|review|testimonial", re.I)
SKIP_EXT = re.compile(r"\.(jpg|jpeg|png|gif|webp|svg|ico|pdf|zip|mp4|mp3|css|js|xml|json|woff2?|ttf)(\?|$)", re.I)
BLOCK_TEXT = ("verify you are human", "verify you are a human", "attention required",
              "just a moment", "access denied", "are you a robot",
              "one moment, please", "checking your browser")


def text_of(html):
    t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html or "")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)).strip()


def error_code(msg):
    m = msg or ""
    if "ERR_NAME_NOT_RESOLVED" in m:
        return "NXDOMAIN"
    if "ERR_CERT" in m or "SSL" in m:
        return "CERT-INVALID"
    if any(k in m for k in ("ERR_CONNECTION_REFUSED", "ERR_CONNECTION_TIMED_OUT", "ERR_CONNECTION_RESET",
                            "ERR_ADDRESS_UNREACHABLE", "ERR_TIMED_OUT", "Timeout")):
        return "DEAD"
    return "ERROR"


def host(u):
    h = (urllib.parse.urlsplit(u).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


class Run:
    def __init__(self, label):
        self.label = label
        self.dir = os.path.join(HERE, "runs", label)
        os.makedirs(os.path.join(self.dir, "pages"), exist_ok=True)
        self.rows = []
        self.n = 0

    def add(self, firm_id, url, role, status=None, final="", html=None, code="", err=""):
        fname = ""
        if html:
            self.n += 1
            fname = "%s__%03d.html" % (firm_id, self.n)
            with open(os.path.join(self.dir, "pages", fname), "w", encoding="utf-8") as fh:
                fh.write(html)
        self.rows.append({"run_label": self.label, "firm_id": firm_id, "url": url, "role": role,
                          "final_url": final, "status": status or "", "error_code": code,
                          "error": (err or "")[:300], "text_chars": len(text_of(html)) if html else "",
                          "read_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                          "file": fname, "sha256": hashlib.sha256(html.encode()).hexdigest() if html else ""})

    def save(self):
        with open(os.path.join(self.dir, "reads.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(self.rows[0]))
            w.writeheader()
            w.writerows(self.rows)


def load_page(ctx, url):
    """(status, final_url, html, error_code, error_text) for one page load."""
    page = ctx.new_page()
    try:
        resp = page.goto(url, timeout=TIMEOUT_MS, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        status = resp.status if resp else None
        html, final, title = page.content(), page.url, page.title()
    except Exception as exc:
        msg = str(exc).splitlines()[0][:300]
        return None, "", None, error_code(msg), msg
    finally:
        page.close()
    txt = text_of(html)
    low = (title + " " + txt[:2000]).lower()
    if status in (401, 403, 429) or (len(txt) < 1500 and any(b in low for b in BLOCK_TEXT)):
        return status, final, None, "BLOCKED", "block or CAPTCHA page (HTTP %s); not worked around" % status
    return status, final, html, "", ""


def fixed_file(ctx, base, path):
    try:
        r = ctx.request.get(urllib.parse.urljoin(base, path), timeout=20000)
        return r.status, r.url, (r.text() if r.status == 200 else None)
    except Exception:
        return None, "", None


def pick_links(html, base, limit):
    hrefs = re.findall(r"""<a\s[^>]*href\s*=\s*["']([^"'#]+)""", html or "", re.I)
    seen, first, rest = set(), [], []
    for h in hrefs:
        u = urllib.parse.urljoin(base, h.strip())
        if not u.startswith("http") or host(u) != host(base) or SKIP_EXT.search(u):
            continue
        key = u.rstrip("/").split("#")[0]
        if key in seen or key == base.rstrip("/"):
            continue
        seen.add(key)
        (first if KEYWORDS.search(u) else rest).append(u)
    return (first + rest)[:limit]


def read_firm(ctx, run, firm_id, url):
    status, final, html, code, err = load_page(ctx, url)
    run.add(firm_id, url, "home", status, final, html, code, err)
    print("%-6s %-42s %s" % (code or "OK", firm_id, err[:70] if err else final[:70]))
    if not html:
        return
    base = final or url
    rp = urllib.robotparser.RobotFileParser()
    st, fu, body = fixed_file(ctx, base, "/robots.txt")
    run.add(firm_id, urllib.parse.urljoin(base, "/robots.txt"), "robots", st, fu, body,
            "" if body is not None else "HTTP", "" if body is not None else "HTTP %s" % st)
    rp.parse((body or "").splitlines())
    for path, role in (("/sitemap.xml", "sitemap"), ("/llms.txt", "llms")):
        st, fu, body = fixed_file(ctx, base, path)
        run.add(firm_id, urllib.parse.urljoin(base, path), role, st, fu, body,
                "" if body is not None else "HTTP", "" if body is not None else "HTTP %s" % st)
    for link in pick_links(html, base, MAX_LINKS):
        if not rp.can_fetch("*", link):
            continue
        time.sleep(PAGE_DELAY_S)
        st, fu, h, c, e = load_page(ctx, link)
        run.add(firm_id, link, "link", st, fu, h, c, e)
        if c == "BLOCKED":
            break


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--upload-only":
        upload_pending()
        return
    jobs_file = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "jobs.tsv")
    with open(jobs_file, encoding="utf-8") as fh:
        jobs = [l.rstrip("\n").split("\t")[:2] for l in fh if l.strip() and not l.startswith("#")]
    run = Run("pc-" + datetime.now().strftime("%Y-%m-%d-%H%M"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1366, "height": 900}, locale="en-US")
        for firm_id, url in jobs:
            try:
                read_firm(ctx, run, firm_id, url)
            except Exception as exc:  # one firm's problem never stops the run
                run.add(firm_id, url, "home", code="ERROR", err=str(exc).splitlines()[0][:300])
            run.save()
            time.sleep(FIRM_DELAY_S)
        browser.close()
    homes = [r for r in run.rows if r["role"] == "home"]
    print("done: %d firms, %d read, %d pages saved; folder runs\\%s"
          % (len(homes), sum(1 for r in homes if r["file"]), sum(1 for r in run.rows if r["file"]), run.label))
    upload_pending()


def upload_pending():
    """Upload this run and any earlier run with reads not yet uploaded (needs upload.cfg)."""
    import uploader
    if not uploader.config():
        print("upload.cfg not found: pages kept on this computer only")
        return
    runs_dir = os.path.join(HERE, "runs")
    for name in sorted(os.listdir(runs_dir)):
        d = os.path.join(runs_dir, name)
        # runs before 16 Dec 2026 (the 13 Dec Texas Strong test) are not uploaded
        if name.startswith("pc-") and name >= "pc-2026-12-16" and os.path.exists(os.path.join(d, "reads.csv")):
            uploader.upload_run(d)


if __name__ == "__main__":
    main()
