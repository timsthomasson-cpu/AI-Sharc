"""Second-network page reads — AI Sharc harness (added 2026-12-09, Tim).

Some firm websites do not answer the audit's server (Railway) but load
normally elsewhere: on 9 Dec 2026, 5 of 16 sites recorded DEAD from Railway
loaded on Tim's computer. A non-answer seen from one network alone is
therefore not evidence that the site is down.

Tim's computer reads those sites with Playwright (pc/pc_reader.py: one
ordinary page load per URL, no logins, no forms; a block or CAPTCHA page is
recorded, not worked around). Each read is loaded into public.pc_page_reads.
This module gives the audit those reads:

  * lookup(url) -> the latest read of that URL (within MAX_AGE_DAYS), or None.
  * A read with html is the page as the second network saw it; the audit
    uses it in place of the failed direct fetch (method "pc-playwright").
  * A read with an error code is the second network's failure: DEAD when
    the server did not answer there either, CERT-INVALID, and so on.

The database is read only when DATABASE_URL is set; reads are cached per
process, one query per host. Tests replace _query.
"""

from __future__ import annotations

import os
import urllib.parse
from typing import Any, Dict, List, Optional

MAX_AGE_DAYS = 14
_CACHE: Dict[str, List[Dict[str, Any]]] = {}


def norm_url(url: str) -> str:
    """Scheme, 'www.', trailing slash, fragment and case of the host do not
    matter when matching a read to a requested URL."""
    p = urllib.parse.urlsplit((url or "").strip())
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = p.path.rstrip("/") or "/"
    return host + path + (("?" + p.query) if p.query else "")


def host_of(url: str) -> str:
    return norm_url(url).split("/")[0]


def _query(host: str) -> List[Dict[str, Any]]:
    """All recent reads for a host. Tests replace this function."""
    if not os.environ.get("DATABASE_URL"):
        return []
    try:
        import psycopg
        with psycopg.connect(os.environ["DATABASE_URL"]) as con, con.cursor() as cur:
            cur.execute(
                """select requested_url, final_url, http_status, error_code, error_text, html,
                          to_char(read_at at time zone 'America/Chicago', 'YYYY-MM-DD')
                     from public.pc_page_reads
                    where url_host = %s and read_at > now() - make_interval(days => %s)
                    order by read_at desc""", (host, MAX_AGE_DAYS))
            cols = ("requested_url", "final_url", "http_status", "error_code", "error_text", "html", "date")
            return [dict(zip(cols, r)) for r in cur.fetchall()]
    except Exception:  # noqa: BLE001 — no second-network read is the safe default
        return []


def lookup(url: str) -> Optional[Dict[str, Any]]:
    host = host_of(url)
    if not host:
        return None
    if host not in _CACHE:
        _CACHE[host] = _query(host)
    want = norm_url(url)
    for r in _CACHE[host]:  # newest first
        if norm_url(r.get("requested_url") or "") == want or norm_url(r.get("final_url") or "") == want:
            return r
    return None


def clear_cache() -> None:
    _CACHE.clear()
