#!/usr/bin/env python3
"""AI Sharc harness — full audit runner (Spec v2.25).

Bridges the evidence fetchers to the rules engine for all 57 rows per firm
(Spec v2.25 s.13: 7 Category results, 32 Items, 18 Ranking Suggestions —
S1 to S17 and C3.2 BBB accreditation and rating consistent with bbb.org).
New audits record spec_version '2.25'. v2.25: points allocation v5 (32 Items;
C2.5-C2.8 area Items from the place record and tx_zips, C5.3 24-hour service,
C7.5 readable website), bands A 60+/B 45+/C 30+, area cap retired, the
strong-listing C for a firm with no readable website, read-gap side and reason
on each Item not read, and a third Google search by name and street. v2.21: S17 Facebook pages (the Meta
place's page and the website's Facebook links, listed with fixes). v2.19: C1.3 retired, C1.1 and C1.2
9 points; bbb.org is not read and C3.2 carries the BBB profile link. v2.15: C2.1 counts the town and ZIP
on any page read, including service-area, location and ZIP-list pages found
from the homepage (find_area_pages); a firm failing C2.1 is capped at C and
flagged Area not confirmed; S14/S15 read the town's area search terms. There are no Gate rows and no
Grade F: a firm with no website, or a website unreadable for a reason on
the firm's side, is scored from its listings, capped at D and flagged No
readable website (Spec s.5); a firm whose website names a different
business with no tie to its listings is capped at D as identity not
confirmed (Spec s.6.6). A reason on AI Sharc's side leaves the audit
unverified (no grade, not ranked).

Usage:
  python3 run_audit.py --validate          # dummy + Airtron validation only
  python3 run_audit.py --run               # run the firms in the firms file
  python3 run_audit.py --run --firms airtron,erics   # subset (testing)

Rules the runner implements (from the task + DESIGN.md):
  * M4 (LocalBusiness JSON-LD): checked on BOTH the homepage and the town
    service page; M4 passes only if valid JSON-LD is on both. If the firm
    has no separate town service page, the homepage alone is judged.
  * Site-root rule: robots.txt, sitemap.xml and llms.txt are fetched from
    the site root (scheme://netloc), never from the recorded page URL.
  * Closed firms (Spec v2.13 s.5) and commercial-only firms (service_type
    'commercial', Spec v2.14 s.13 — the standard tasks are residential)
    are not audited; they are recorded in closed-firms.json /
    excluded-firms.json.
  * Listing Items G6.1 Google, G6.2 Meta, G6.3 Yelp (Spec s.6.3): a
    platform that was searched and has no listing for the firm is Missing;
    a platform that could not be checked is Not accessible (Not
    confirmed). Google is read through the Google Places API
    (evidence/google_places.py, Spec v2.14 s.4) for G1, G6.1, C1.1, C1.2,
    C1.4, C5.1, C5.2, C6.1 and the closed-status check; only the place ID,
    the per-Item result, the Maps link and checked_at are written — Google's
    wording and figures are used in memory only. Without
    GOOGLE_PLACES_API_KEY, or when a call fails, Google is Not accessible
    (Not confirmed) for those Items. The Meta place is read by place ID
    through the Places CLI, and a firm with no Meta place ID is Not
    confirmed for G6.2 unless the firm record says the Meta place feed for
    its area was checked; Yelp is found by web search and read with the
    browser page-text service, or a Playwright rendered read where that
    service is unavailable; an empty or failed search, or a blocked page,
    is Not confirmed, not Missing.
  * The runner does NOT call the Model API per firm (run_agent.py does).
  * Run record carries run_id + evidence_source for the loader, and the
    v2.14 fields no_readable_website, access_reason and
    identity_not_confirmed. A delivery-check output (Spec s.4.2) is
    written per firm.
  * No firm is contacted; no Report Card is issued.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from aisharc_harness.evidence import fetchers as F
from aisharc_harness.evidence import google_places as GP
from aisharc_harness.evidence import google_yelp as GY
from aisharc_harness.rules.directories import AREA_WORDS
from aisharc_harness.rules.engine import NOT_READ_PREFIX as _NOT_READ_PREFIX
from aisharc_harness.rules.engine import (
    CATEGORY_ORDER, GOOGLE_NOT_STORED, ITEM_CATALOG, SUGGESTION_IDS, Definitions,
    SPEC_VERSION as ENGINE_SPEC_VERSION, load_audit_definitions,
    ROWS_TOTAL, CATEGORY_ROWS, ITEM_ROWS, SUGGESTION_ROWS,
    norm_licence, norm_phone, norm_text, score_audit, website_access,
)

# Tim's decision 2026-11-18: runs are identified by date AND time, so a
# same-day re-run is a distinct run from the earlier run that day. Date and
# time are both taken in America/Chicago (Tim's timezone): the VM clock is
# UTC, so date.today() alone would date a run by the UTC day. RUN_TIME is
# the run's start time, HHMM 24-hour form (e.g. "1709").
try:
    from zoneinfo import ZoneInfo
    _RUN_NOW = datetime.now(ZoneInfo("America/Chicago"))
except Exception:  # zoneinfo/tzdata unavailable: fall back to VM local time
    _RUN_NOW = datetime.now()
RUN_DATE = _RUN_NOW.date().isoformat()  # Dynamic: the actual run date. Was hardcoded "2026-11-15" (inherited from the v1.22 Texas study copy); a stale date misdates every audit. Fixed 2026-11-17 before the first real v2.1 Houston audits.
RUN_TIME = _RUN_NOW.strftime("%H%M")
# checked_at / filename timestamp (Spec v2.6 s.13): the run's start instant,
# _RUN_NOW itself, in America/Chicago. checked_at is ISO 8601 with seconds
# and offset (e.g. 2026-11-18T17:13:00-06:00); the filename timestamp is the
# same instant in compact form (20261118T171300-0600) — the ISO 'T'
# separator is kept, never lowercased. One instant for the whole run, so
# every firm in a run shares it (as RUN_DATE / RUN_TIME already do).
# checked_at is the SINGLE identity field in the run record (Spec v2.6
# s.13): it carries the date, time and offset, so there are no separate
# date_checked / time_checked / timezone fields in the run record.
CHECKED_AT = _RUN_NOW.isoformat(timespec="seconds")
FILENAME_TIMESTAMP = _RUN_NOW.strftime("%Y%m%dT%H%M%S%z")
RUN_ID = "%s-%s-v%s" % (RUN_DATE, RUN_TIME, ENGINE_SPEC_VERSION.replace(".", ""))  # Dynamic run id: date + time + spec version (e.g. -v219; "-v214" was hardcoded until 2026-12-11, so v2.15 audits carried it too; was "-v26" before). Was RUN_DATE + "-v21" (date only), so a same-day re-run collided with the first run's identity. Was hardcoded "2026-11-15-reaudit-55" (Texas study) before that.
# Spec v2.35 s.13: new audits record spec_version '2.35' with 57 rows (0/7/31/19, total scaled over the points
# checked); v2.29 audits had the same rows, unscaled (C1.2 is S18). v2.25 audits
# had 57 rows (0/7/32/18). v2.21 audits had 51
# rows (0/7/26/18); v2.19 audits 50 rows (0/7/26/17; C1.3 retired). v2.15 audits had 51 rows (0/7/27/17), v2.14 audits 48 rows (0/7/27/14). Audits stamped 2.1-2.6
# (36 rows) are test data.
SPEC_VERSION = ENGINE_SPEC_VERSION
# Vendor / Product (Tim's decision 2026-11-18): which Shopping Agent
# gathered the audit data. Vendor = the corporation (Meta, OpenAI,
# Anthropic, Google, Perplexity, xAI, AI Sharc); Product = the actual
# tool/agent (MUSE-SPARK, Meta AI, ChatGPT Work, ChatGPT Dots, Claude,
# Gemini, harness). The scored audit is gathered by the harness itself
# (run_audit.py), so the values are AI Sharc / harness.
# Spec v2.14 s.13 "Official audit" (Tim, 2026-11-28): agent audits are
# retired; the official audit is the harness audit run by Claude. This
# engine writes only spec_version 2.14 audits, so --vendor / --product
# may not name another agent (set_agent_context rejects it).
VENDOR = "AI Sharc"
PRODUCT = "harness"
HARNESS_VENDOR = VENDOR
HARNESS_PRODUCT = PRODUCT
QUERY = "AC installation and repair"
TOWN = "Coppell"
ZIP = "75019"
TOWN_ZIP = "Coppell, TX 75019"
PRIMARY_CATEGORY = "HVAC Contractor"

# --- Per-firm town context (study generalization, 2026-11-14) --------------
# TOWN/ZIP/TOWN_ZIP above are the module defaults (Coppell, for --validate
# and the original 19-firm run). For the study, build_evidence() calls
# set_town_context() from each firm's record before any evidence is read,
# so the town service page, the town+ZIP check, C2.1 and the Yelp /
# Birdeye / BBB searches all use that firm's town. The run is sequential
# per firm, so module globals are safe here.
_CUR_TOWN = TOWN
_CUR_TOWN_SLUG = "coppell"          # town name lowercased, spaces kept
_CUR_TOWN_HYPHEN = "coppell"        # town name lowercased, spaces -> "-"
_CUR_ZIP = ZIP


# Area search terms for the query's town and ZIP (Spec v2.15 s.13): a list of
# {"term", "term_type"} from reference.area_search_terms, put in the
# registry's query block by orchestrator/firm_registry.py and set here by
# orchestrator/run_query.py. Read by S14 and S15 and by the area-page search
# below; never used to score C2.1, which needs the town and ZIP themselves.
AREA_TERMS: list = []


def with_scheme(url):
    """A website saved without a scheme ("schaffermech.com") gets
    "https://" in front, so the fetcher can open it (Tim, 2026-12-04: 76
    firm records had none, and those firms came out unverified with
    nothing read). Anything else is returned unchanged."""
    if not isinstance(url, str):
        return url
    u = url.strip()
    if u and not re.match(r"^[a-z][a-z0-9+.-]*://", u, re.I):
        u = "https://" + u.lstrip("/")
    return u


def _safe_urljoin(base: str, href: str) -> str:
    """urljoin that returns "" for a link Python cannot parse (for example
    "//[request-service-menu-url]", a template placeholder left on a firm's
    site, which raised ValueError and stopped a whole batch on 4 Dec). The
    empty result has no host, so callers skip it as an off-site link."""
    try:
        return urllib.parse.urljoin(base, href)
    except ValueError:
        return ""


def area_terms(*types: str) -> list:
    """The town's area search terms of the given types (all when none)."""
    return [t["term"] for t in AREA_TERMS
            if t.get("term") and (not types or t.get("term_type") in types)]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def _title_and_h1(html: str) -> tuple:
    """The page title and the first main heading, as plain text."""
    def _clean(x):
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x or "")).strip()
    t = re.search(r"<title[^>]*>(.*?)</title>", html or "", re.I | re.S)
    h = re.search(r"<h1[^>]*>(.*?)</h1>", html or "", re.I | re.S)
    return _clean(t.group(1) if t else ""), _clean(h.group(1) if h else "")


_AREA_LINK_WORDS = ("service-area", "service_area", "areas-we-serve", "areas-served",
                    "area-we-serve", "where-we-serve", "areas", "locations",
                    "location", "cities", "city", "communities", "zip",
                    "neighborhood", "neighbourhood", "serving")


def find_area_pages(home_html: str, home_url: str, notes: list,
                    already: set, limit: int = 10, second_hop: int = 5) -> list:
    """Spec v2.15 s.6.2: C2.1 counts any page of the website the audit reads.
    Besides the homepage, service page, contact and warranty pages, read up to
    `limit` (10 from Spec v2.24; 4 before) same-site pages that look like service-area, location or ZIP-list
    pages, preferring links that carry the ZIP or the area name, then up to
    `second_hop` (5 from Spec v2.24; 2 before) links from those pages that carry the ZIP or area name.
    Returns [{"url", "title", "h1", "text", "html"}]."""
    host = urllib.parse.urlparse(home_url).netloc
    zip_ = _CUR_ZIP
    strong = [zip_] + [_slug(t) for t in area_terms("area_name")]
    strong = [x for x in strong if x]

    def _candidates(html, base):
        out = []
        for m in re.finditer(r'<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>',
                             html or "", re.I | re.S):
            href, label = m.group(1).strip(), re.sub(r"<[^>]+>", " ", m.group(2))
            cand = _safe_urljoin(base, href)
            if urllib.parse.urlparse(cand).netloc != host:
                continue
            key = (cand.lower() + " " + _slug(label))
            score = 0
            if any(x in key for x in strong):
                score = 3
            elif _CUR_TOWN_HYPHEN in key and any(w in key for w in _AREA_LINK_WORDS):
                score = 2
            elif any(w in key for w in _AREA_LINK_WORDS):
                score = 1
            if score:
                out.append((score, cand.rstrip("/")))
        best = {}
        for sc, u in out:
            best[u] = max(sc, best.get(u, 0))
        return sorted(best.items(), key=lambda kv: -kv[1])

    pages, seen = [], {u.rstrip("/") for u in already if u}

    def _read(url):
        ev = F.fetch_url(url)
        if ev.accessible and ev.exact:
            title, h1 = _title_and_h1(ev.exact)
            pages.append({"url": url, "title": title, "h1": h1,
                          "text": F.html_to_text(ev.exact), "html": ev.exact})
            notes.append("Area page read (Spec v2.15 s.6.2): %s" % url)
        else:
            notes.append("Area page linked but not readable: %s (%s)" % (url, ev.reason))

    for url, _sc in _candidates(home_html, home_url):
        if len(pages) >= limit:
            break
        if url in seen:
            continue
        seen.add(url)
        _read(url)
    hop = 0
    for pg in list(pages):
        for url, sc in _candidates(pg["html"], pg["url"]):
            if hop >= second_hop:
                break
            if sc < 3 or url in seen:
                continue
            seen.add(url)
            _read(url)
            hop += 1
    return pages


def set_town_context(town: str, zip_code: str) -> None:
    """Point the module's town globals at one firm's town (study runs)."""
    global TOWN, ZIP, TOWN_ZIP, _CUR_TOWN, _CUR_TOWN_SLUG, _CUR_TOWN_HYPHEN
    global _CUR_ZIP
    TOWN = town
    ZIP = zip_code
    TOWN_ZIP = "%s, TX %s" % (town, zip_code)
    _CUR_TOWN = town
    _CUR_TOWN_SLUG = town.lower()
    _CUR_TOWN_HYPHEN = town.lower().replace(" ", "-")
    _CUR_ZIP = zip_code


def set_agent_context(vendor: str, product: str) -> None:
    """Point the module's Vendor/Product globals at the Shopping Agent
    that gathered this run's audit data (Tim's decision 2026-11-18).
    Spec v2.14 s.13 (Tim, 2026-11-28): agent audits are retired, so a
    v2.14 audit is always the harness audit (AI Sharc / harness); any
    other Vendor/Product is rejected with ValueError."""
    if SPEC_VERSION in ("2.14", "2.15", "2.19", "2.21", "2.25", "2.29", "2.35", "2.36") and (
            str(vendor).strip().lower() != HARNESS_VENDOR.lower()
            or str(product).strip().lower() != HARNESS_PRODUCT.lower()):
        raise ValueError(
            "vendor/product %r/%r rejected: Spec v2.14 s.13 retires agent "
            "audits; a v2.14 audit is the harness audit (%s / %s)"
            % (vendor, product, HARNESS_VENDOR, HARNESS_PRODUCT))
    global VENDOR, PRODUCT
    if SPEC_VERSION in ("2.14", "2.15", "2.19", "2.21", "2.25", "2.29", "2.35", "2.36"):
        vendor, product = HARNESS_VENDOR, HARNESS_PRODUCT  # canonical spelling
    VENDOR = vendor
    PRODUCT = product


# --- Spec v2.6 s.13 file naming (Tim's decision 2026-11-19, unchanged from v2.5) ---------------
# runs/<YYYY-MM-DD>/<firm_id>/<firm_id>__<query_id>__<vendor>-<product>__
# <YYYYMMDDTHHMMSS±hhmm>__<audit-data|summary|human-review|delivery-check>.json
# query_id = <trade>-<town>-<zip>-t<task>, all lowercase (trade =
# hvac/plumbing/electrical/roofing; town = town name with spaces and
# punctuation removed; zip = 5-digit ZIP; task = 1, 2 or 3).
# Examples: hvac-houston-77002-t2, hvac-coppell-75019-t1,
# hvac-wichitafalls-76301-t3. The filename timestamp keeps the ISO 'T'
# separator; only the query_id is all lowercase — never lowercase the 'T'.
# The vendor/product segment is slugified the same way (lowercase, all
# non-alphanumerics removed, e.g. "AI Sharc" -> "aisharc"), so the
# filename carries exactly one hyphen there, between vendor and product.
# The loader (load_run.py) applies this same slug rule when it checks a
# v2.6 filename against the run record — the two must stay in step.
# Applies to NEW audits only: existing audit files are never renamed
# (the 2026-11-18 files were recorded without seconds and cannot be
# renamed to the new pattern honestly).

def _slug_segment(value: str) -> str:
    """Lowercase, all non-alphanumerics removed (e.g. 'AI Sharc' ->
    'aisharc', 'MUSE-SPARK' -> 'musespark')."""
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def build_query_id(trade: str, town: str, zip_code: str, task: int) -> str:
    """query_id per Tim's rule 2026-11-19: <trade>-<town>-<zip>-t<task>,
    all lowercase, town with spaces and punctuation removed."""
    town_slug = re.sub(r"[^a-z0-9]", "", (town or "").lower())
    return "%s-%s-%s-t%d" % ((trade or "").lower(), town_slug,
                             zip_code, task)


_TRADE_BY_PRIMARY_CATEGORY = {
    "HVAC Contractor": "hvac",
    "Plumbing Contractor": "plumbing",
    "Plumber": "plumbing",
    "Electrical Contractor": "electrical",
    "Electrician": "electrical",
    "Roofing Contractor": "roofing",
    "Roofer": "roofing",
}


def derive_trade(firm: dict) -> str:
    """The audit's trade, lowercased ('hvac', 'plumbing', 'electrical',
    'roofing'). The firm registry carries it (firms-houston-2026-11-18.json
    'trade'); otherwise it is derived from the Primary Business Category
    (e.g. 'HVAC Contractor' -> 'hvac')."""
    trade = (firm or {}).get("trade")
    if trade:
        return str(trade).lower()
    return _TRADE_BY_PRIMARY_CATEGORY.get(
        PRIMARY_CATEGORY, PRIMARY_CATEGORY.split()[0].lower())


def derive_task_number(firm: dict, query: str) -> int:
    """The shopping-query task number (1, 2 or 3) for this audit. The
    Houston registry carries it per firm ('first_task': the task where
    the firm first appeared); otherwise it is derived from the query
    wording, the same way run_houston_audit.py groups queries — the
    combined 'installation and repair' query is Task 1, a repair-only
    query is Task 2, an installation(-only) query is Task 3. There is
    no task number stored anywhere else in run_audit.py, so a query
    naming neither service defaults to Task 1 (the combined query)."""
    first_task = (firm or {}).get("first_task")
    if first_task is not None:
        try:
            task = int(first_task)
        except (TypeError, ValueError):
            task = 0
        if task in (1, 2, 3):
            return task
    q = (query or "").lower()
    if "installation" in q and "repair" in q:
        return 1
    if "repair" in q:
        return 2
    if "installation" in q or "replacement" in q:
        return 3
    return 1


def audit_filename_prefix(firm_id: str, query_id: str, vendor: str,
                          product: str, filename_timestamp: str) -> str:
    """The shared filename prefix for one audit's four output files:
    <firm_id>__<query_id>__<vendor>-<product>__<timestamp>."""
    return "%s__%s__%s-%s__%s" % (
        firm_id, query_id, _slug_segment(vendor), _slug_segment(product),
        filename_timestamp)


def find_output_file_for_run(out_dir: str, kind: str, run: dict) -> str | None:
    """The output file for one audit's run record, by its exact filename
    prefix. Audit-per-query (Spec v2.6 s.13): one firm dir can hold several
    audits (different query_id), so the first-sorted file is the WRONG file
    for a later query — the exact prefix must be used. Falls back to
    find_output_file when the run record cannot build a prefix (legacy)."""
    try:
        checked_at = datetime.fromisoformat(run.get("checked_at") or "")
        ts = checked_at.strftime("%Y%m%dT%H%M%S%z")
        prefix = audit_filename_prefix(
            run.get("firm_id", ""), run.get("query_id", ""),
            run.get("vendor", ""), run.get("product", ""), ts)
        path = os.path.join(out_dir, "%s__%s.json" % (prefix, kind))
        if os.path.exists(path):
            return path
    except (ValueError, TypeError):
        pass
    return find_output_file(out_dir, kind)


def find_output_file(out_dir: str, kind: str) -> str | None:
    """The path of one per-firm output file, new name first, legacy name
    as fallback. kind is one of 'audit-data', 'summary', 'human-review',
    'delivery-check'. New (v2.5/v2.6) files are
    <prefix>__<kind>.json; pre-v2.5 files are <kind>.json. Returns None
    when neither exists (callers treat a missing summary/delivery-check
    as they did before — a warning, not a failure)."""
    new_names = sorted(
        f for f in os.listdir(out_dir)
        if f.endswith("__%s.json" % kind)) if os.path.isdir(out_dir) else []
    if new_names:
        return os.path.join(out_dir, new_names[0])
    legacy = os.path.join(out_dir, "%s.json" % kind)
    return legacy if os.path.exists(legacy) else None

BRANDS = (
    "Trane", "Carrier", "Lennox", "Goodman", "Rheem", "York", "Bryant",
    "American Standard", "Ruud", "Amana", "Daikin", "Mitsubishi", "Fujitsu",
    "Bosch", "Heil", "Tempstar", "Coleman",
)
SYSTEM_TYPES = (
    "central air", "ductless", "mini-split", "mini split", "heat pump",
    "furnace", "package unit", "split system", "air handler", "condenser",
    "evaporator coil", "ductwork",
)
DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday",
             "saturday", "sunday")
DAY_ABBR = ("mon", "tue", "tues", "wed", "thu", "thur", "thurs", "fri",
            "sat", "sun")

PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}(?!\d)")
LICENCE_RE = re.compile(r"\b(?:TACLA|TACLB|TECL)\s*\d+[A-Z]?\b")
YEAR_RE = re.compile(
    r"(?:since|founded(?: in)?|established(?: in)?|serving since"
    r"|in business since|est\.?)\s*:?\s*(19\d{2}|20\d{2})", re.I)
RATING_RE = re.compile(r"(\d\.\d)\s*(?:★|stars?|/ ?5|out of 5)", re.I)
COUNT_RE = re.compile(r"([\d,]+)\+?\s*(?:google\s*)?(?:reviews?|ratings?)", re.I)
TIME_RE = re.compile(r"\d{1,2}(:\d{2})?\s*(?:am|pm|AM|PM)")


# ---------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------


def tel_link_phones(html: str) -> list:
    """Phones in tel: links (Spec v2.27 s.6.6: a tel: link counts as a phone
    an agent can read)."""
    out = []
    for m in re.finditer(r'href=["\']tel:([^"\']+)["\']', html or "", re.I):
        raw = urllib.parse.unquote(m.group(1)).strip()
        if norm_phone(raw) and raw not in out:
            out.append(raw)
    return out


def find_phones(text: str) -> list:
    """All phone numbers in a block of text, in order, de-duplicated."""
    seen, out = set(), []
    for m in PHONE_RE.finditer(text or ""):
        raw = m.group(0).strip()
        norm = norm_phone(raw)
        if norm and norm not in seen:
            seen.add(norm)
            out.append(raw)
    return out


def _clean_site_name(candidate: str | None, firm_name: str) -> str | None:
    """Clean a candidate website name: unescape entities, strip a trailing
    ': description' / ' - description' / ' | description' (a page title,
    not the business name), and use the firm name when the candidate
    starts with it. Returns None when there is no usable name."""
    import html as _html
    c = _html.unescape((candidate or "").strip())
    for sep in (":", " - ", " | ", " – ", " — "):
        if sep in c:
            head = c.split(sep, 1)[0].strip()
            if head:
                c = head
                break
    if not c:
        return None
    if firm_name and norm_text(c).startswith(norm_text(firm_name)):
        return firm_name
    return c


# Page titles that are not a business name: bot-challenge, error and
# placeholder pages (seen as website names in the 10 Dec 2026 audits: "Just
# a moment...", "Robot Challenge Screen", "SITE NOT FOUND"), which made G1
# and G6.1-G6.3 fail on a name the firm never used.
_PLACEHOLDER_TITLE_RE = re.compile(
    r"^(just a moment|one moment,? please|checking your browser|please wait|"
    r"attention required|robot challenge|access denied|cloudflare\b|"
    r"forbidden|403\b|404\b|500\b|502\b|503\b|page not found|not found|"
    r"site not found|website not found|error\b|coming soon|under construction|"
    r"account suspended|index of\b|domain .*for sale|this domain|"
    r"default web site page|welcome to nginx)\b"
    r"|^(it works|untitled|home page|home)\W*$",
    re.I)
# Words that describe the trade, not a business; a title made only of them
# (for example "Hot Water" or "AC Repair Houston") is not a business name.
_GENERIC_TITLE_WORDS = {
    "home", "welcome", "hot", "water", "heater", "heaters", "ac", "a/c", "air",
    "conditioning", "conditioner", "heating", "cooling", "hvac", "repair",
    "repairs", "service", "services", "installation", "replacement",
    "plumbing", "plumber", "electrical", "electrician", "roofing", "contractor",
    "contractors", "company", "tx", "texas", "best", "near", "me",
    "and", "&", "the", "in", "of", "for", "your", "residential", "commercial",
    # v2.27: service phrases seen as website names ("Air Duct Cleaning")
    "duct", "ducts", "cleaning", "cleaner", "vent", "vents", "dryer", "mold",
    "removal", "remediation", "insulation", "attic", "furnace", "furnaces",
    "maintenance", "tune", "up", "emergency"} | AREA_WORDS


_DOMAIN_NAME_RE = re.compile(r"^(www\.)?[a-z0-9-]+(\.[a-z0-9-]+)*\.(com|net|org|us|biz|info|co|io|pro|services?|tx\.us)$", re.I)


def is_placeholder_name(name: str | None) -> bool:
    """True for a candidate name that is a challenge, error or placeholder
    page title, or only generic trade words. From Spec v2.27 s.6.6 also a
    bare domain name ('EARTHAIRCONDITIONING.COM') and a text with digits and
    fewer than two words of letters ('Houston A 3')."""
    c = (name or "").strip()
    if not c:
        return True
    if _PLACEHOLDER_TITLE_RE.match(c):
        return True
    if _DOMAIN_NAME_RE.match(c.replace(" ", "")):
        return True
    if re.search(r"\d", c) and len(re.findall(r"[A-Za-z]{2,}", c)) < 2:
        return True
    # Initials are not a business name (22 Dec 2026: John Moore Services' logo text "JM" was taken as
    # the website name, so the listings did not match and identity was not confirmed; Spec v2.35
    # amendment, Tim 2026-12-22): one word of three letters or fewer is skipped and the next source tried.
    if len(c.split()) == 1 and len(re.sub(r"[^A-Za-z]", "", c)) <= 3:
        return True
    words = re.findall(r"[a-z/&]+", c.lower())
    return bool(words) and all(w in _GENERIC_TITLE_WORDS for w in words)


def site_name_from_html(html: str, url: str, firm_name: str) -> tuple:
    """The business name as shown on the website, and how it was found.

    Spec v2.27 s.6.6 order: the LocalBusiness / Organization JSON-LD name,
    og:site_name, the firm name when it appears in the visible text, the
    header logo's alt text, then the <title>'s first segment. A candidate
    that is a placeholder, a bare domain or a service phrase is skipped and
    the next one is tried. Returns (name, method); (None, why) when the
    website shows no name.
    """
    tried = []
    ld = F.parse_json_ld(html or "")
    node = ld.get("node") or {}
    if node.get("name"):
        name = _clean_site_name(str(node["name"]), firm_name)
        if name and not is_placeholder_name(name):
            return name, "json-ld name"
        tried.append("json-ld name %r not a business name" % str(node["name"])[:60])
    m = re.search(
        r'<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']+)',
        html or "", re.I)
    if m:
        name = _clean_site_name(m.group(1), firm_name)
        if name and not is_placeholder_name(name):
            return name, "og:site_name"
        tried.append("og:site_name not a business name")
    text = F.html_to_text(html or "")
    if firm_name and norm_text(firm_name) in norm_text(text):
        return firm_name, "firm name found in visible text"
    for m in re.finditer(r"<img[^>]+>", html or "", re.I):
        tag = m.group(0)
        if not re.search(r"logo", tag, re.I):
            continue
        a = re.search(r'alt=["\']([^"\']+)', tag, re.I)
        if a:
            name = _clean_site_name(re.sub(r"(?i)\blogo\b", "", a.group(1)).strip(" -|"), firm_name)
            if name and not is_placeholder_name(name):
                return name, "header logo alt text"
        break
    m = re.search(r"<title[^>]*>(.*?)</title>", html or "", re.S | re.I)
    if m:
        title = F.html_to_text(m.group(1)).strip()
        # A title segment that holds the firm's name is the business name
        # ("Seabrook AC Repair | John Moore Services"; Spec v2.35 amendment).
        if firm_name and norm_text(firm_name) and norm_text(firm_name) in norm_text(title):
            return firm_name, "firm name in the page <title>"
        name = _clean_site_name(title, firm_name)
        if name and not is_placeholder_name(name) and not is_placeholder_name(title):
            return name, "page <title> first segment"
        # The part after the separator can be the business name
        # ("AC Repair Houston | Smith Air").
        for sep in (" | ", " – ", " — ", " - ", ":"):
            if sep in title:
                tail = title.rsplit(sep, 1)[1].strip()
                if tail and not is_placeholder_name(tail):
                    return tail, "page <title> last segment"
        if name:
            return None, "page <title> is a placeholder, a domain or a service phrase, not a name"
    return None, "no name found" + ("; " + "; ".join(tried) if tried else "")


def find_service_page(home_html: str, home_url: str) -> str | None:
    """A town service page linked from the homepage, if any.

    Scores same-host links: the town name in the URL or anchor text, and a
    service-area / locations path. Returns the best link, or None."""
    links = re.findall(
        r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
        home_html or "", re.S | re.I)
    best, best_score = None, 0
    for href, anchor in links:
        href = href.strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        abs_url = _safe_urljoin(home_url, href)
        if urllib.parse.urlparse(abs_url).netloc != \
                urllib.parse.urlparse(home_url).netloc:
            continue
        score = 0
        low_href, low_anchor = abs_url.lower(), F.html_to_text(anchor).lower()
        if _CUR_TOWN_SLUG in low_href or _CUR_TOWN_HYPHEN in low_href:
            score += 3
        if _CUR_TOWN_SLUG in low_anchor:
            score += 1
        if any(p in low_href for p in ("service-area", "service-areas",
                                       "areas-we-serve", "locations",
                                       "service_area")):
            score += 2
        if "service area" in low_anchor:
            score += 1
        if score > best_score:
            best, best_score = abs_url, score
    return best if best_score >= 3 else None


def scan_warranty(text: str) -> dict:
    """The six-line warranty card (Spec s.6.7): each line True if its
    markers appear in a window around a 'warranty' mention, with the
    matched snippet. A card in the exact six-line form is rare; most
    sites will show 0 lines, which the engine reads as Not accessible
    (card not published)."""
    w = text or ""

    def window(alt_sets, need_year=False):
        """First warranty-window matching any alternative marker set."""
        for m in re.finditer(r"warranty", w, re.I):
            lo = max(0, m.start() - 120)
            hi = min(len(w), m.end() + 220)
            win = w[lo:hi]
            low = win.lower()
            for markers in alt_sets:
                if all(n.lower() in low for n in markers):
                    if need_year and not re.search(r"\d+\s*(?:year|yr)", low):
                        continue
                    return " ".join(win.split())
        return None

    def claim_line():
        m = re.search(
            r"call (?:us )?first|diagnose|tell you[^.;]{0,80}before (?:any )?work"
            r"|order (?:the )?part", w, re.I)
        return m.group(0).strip() if m else None

    found = {
        "new_parts": window([["parts", "manufacturer"], ["parts", "factory"],
                             ["new", "parts"]], need_year=True),
        "new_labour": window([["labor", "install"], ["labour", "install"],
                              ["labor", "new"], ["labour", "new"],
                              ["labor", "workmanship"],
                              ["labour", "workmanship"]], need_year=True),
        "repair_parts_labour": window([["repair", "parts", "labor"],
                                       ["repair", "parts", "labour"],
                                       ["repair", "warranty"]], need_year=True),
        "registration": window([["regist", "day"], ["regist", "days"]]),
        "transferable": window([["transferable"]]),
        "claim_line": claim_line(),
    }
    return {k: (v if isinstance(v, str) else bool(v)) for k, v in found.items()}


_NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
              "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
              "twelve": 12, "fifteen": 15, "twenty": 20}
_YEARS_RE = re.compile(
    r"\b(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|"
    r"twelve|fifteen|twenty)[-\s]+(?:\(\d{1,2}\)\s*)?(?:full\s+)?(?:years?|yrs?)\b",
    re.I)
_PARTS_WORDS = r"parts|equipment|manufacturer|compressor|unit"
_LABOUR_WORDS = r"labou?r|workmanship|installation|install"


def _snip(text: str, start: int, end: int, pad: int = 60) -> str:
    return " ".join(text[max(0, start - pad):min(len(text), end + pad)].split())


def scan_warranty_years(text: str) -> dict:
    """C4.6 (Spec v2.14 s.6.4): a parts (or manufacturer equipment)
    warranty with a number of years and a labour warranty with a number of
    years. A number of years counts for parts (or labour) when it sits
    within 60 characters of a parts (or labour) word, inside 300
    characters of a 'warranty' / 'guarantee' mention. 'Lifetime' is not a
    number of years and is not counted."""
    t = text or ""
    out = {"warranty_mentioned": bool(re.search(r"warrant|guarantee", t, re.I)),
           "parts_years": None, "parts_text": None,
           "labour_years": None, "labour_text": None}
    for m in re.finditer(r"warrant(?:y|ies|ied)|guarantee", t, re.I):
        lo, hi = max(0, m.start() - 300), min(len(t), m.end() + 300)
        win = t[lo:hi]
        for y in _YEARS_RE.finditer(win):
            raw = y.group(1).lower()
            years = int(raw) if raw.isdigit() else _NUM_WORDS.get(raw)
            if not years:
                continue
            # The number belongs to the nearer of a parts word and a labour
            # word ("10-year parts and 2-year labor": 10 is parts, 2 labour).
            lo_n, hi_n = max(0, y.start() - 60), min(len(win), y.end() + 60)

            def dist(words):
                best = None
                for w in re.finditer(words, win[lo_n:hi_n], re.I):
                    ws, we = lo_n + w.start(), lo_n + w.end()
                    d = max(0, y.start() - we, ws - y.end())
                    best = d if best is None else min(best, d)
                return best
            dp, dl = dist(_PARTS_WORDS), dist(_LABOUR_WORDS)
            snippet = _snip(win, y.start(), y.end())
            kind = None
            if dp is not None and (dl is None or dp < dl):
                kind = "parts"
            elif dl is not None and (dp is None or dl < dp):
                kind = "labour"
            elif dp is not None:      # equally near both: 'parts and labor 1 year'
                kind = "both"
            for part in (("parts", "labour") if kind == "both" else (kind,) if kind else ()):
                if out[part + "_years"] is None:
                    out[part + "_years"], out[part + "_text"] = years, snippet
        if out["parts_years"] and out["labour_years"]:
            break
    return out


def _first(pattern: str, text: str, flags=re.I) -> str | None:
    m = re.search(pattern, text or "", flags)
    if not m:
        return None
    return _snip(text, m.start(), m.end(), pad=50)


# S11 installation estimate lines per trade (engine.S11_LINES; HVAC from
# the Spec, plumbing / electrical / roofing approved by Tim 2026-11-28).
# Each line is a tuple of patterns that must ALL be found, each near an
# estimate / quote / 'includes' word, for the website to state whether the
# estimate covers that line. Judgment calls (run report): 'permits' alone
# stands for 'permits and inspection'; roofing decking needs a per-sheet
# price mention; roofing underlayment, flashing and ventilation need all
# three words.
_REMOVAL_OLD = (r"(?:remov\w*|haul(?:ing|ed)? away|dispos\w+|tear[- ]?out)"
                r"[^.;]{0,40}(?:old|existing)|(?:old|existing)[^.;]{0,40}"
                r"(?:remov\w*|haul(?:ed)? away|dispos\w+)")
S11_LINE_PATTERNS = {
    "HVAC": (("permits", (r"permits?",)),
             ("old_unit_removal", (_REMOVAL_OLD,)),
             ("thermostat", (r"thermostat",)),
             ("ductwork", (r"duct(?:work|s)?\b",))),
    "Plumbing": (("permits_inspection", (r"permits?",)),
                 ("old_fixture_removal", (_REMOVAL_OLD,)),
                 ("valves_supply_fittings", (r"valves?|supply lines?|fittings?",)),
                 ("wall_patching", (r"patch\w*[^.;]{0,40}(?:walls?|drywall|access|openings?)|"
                                    r"(?:walls?|drywall|access openings?)[^.;]{0,40}patch\w*",))),
    "Electrical": (("permits_inspection", (r"permits?",)),
                   ("utility_coordination", (r"meter (?:pull|reconnect\w*|disconnect\w*)|"
                                             r"utility coordination|coordinat\w+ with (?:the )?"
                                             r"(?:utility|oncor|centerpoint|power company)|"
                                             r"(?:utility|oncor|centerpoint)[^.;]{0,40}"
                                             r"(?:disconnect|reconnect)\w*",)),
                   ("breakers_wiring_materials", (r"breakers?|wiring|materials",)),
                   ("drywall_patching", (r"patch\w*[^.;]{0,40}drywall|drywall[^.;]{0,40}"
                                         r"(?:patch\w*|repair\w*)",))),
    "Roofing": (("permits", (r"permits?",)),
                ("tear_off_disposal", (r"tear[- ]?off|(?:remov\w*|dispos\w+|haul\w*)[^.;]{0,40}"
                                       r"(?:old|existing)\s+(?:roof\w*|shingles?|layers?)",)),
                ("decking_per_sheet", (r"(?:deck(?:ing)?|plywood|osb)[^.;]{0,80}(?:per|a|each)\s+sheet|"
                                       r"(?:per|a|each)\s+sheet[^.;]{0,80}(?:deck(?:ing)?|plywood|osb)",)),
                ("underlayment_flashing_ventilation", (r"underlayment", r"flashing",
                                                       r"ventilation|vents?\b"))),
}
_ESTIMATE_WORDS = (r"estimate|quote|proposal|install(?:ation)? (?:includes|package|price)|"
                   r"includes|included|covers|covered")
# S12 sales-visit question examples per trade (engine.S12_EXAMPLES).
S12_PATTERNS = {
    "HVAC": (r"load calculation|manual j",
             r"duct(?:work)? inspection|inspect(?:ion of)? (?:the |your )?duct"),
    "Plumbing": (r"tankless[^.;]{0,80}\btank\b|\btank\b[^.;]{0,80}tankless|"
                 r"water heater siz\w+|siz\w+ (?:a |your |the )?(?:new )?water heater",
                 r"camera inspection|sewer (?:line )?camera|video (?:sewer |pipe )?inspection|"
                 r"camera[^.;]{0,30}sewer",
                 r"water[- ]pressure test\w*|pressure test\w*"),
    "Electrical": (r"load calculation|panel capacity|(?:panel|service) upgrade[^.;]{0,60}"
                   r"(?:amp|load|capacity)",
                   r"\bgfci\b|\bafci\b",
                   r"\bev charg\w*|electric vehicle charg\w*|level 2 charg\w*"),
    "Roofing": (r"(?:existing|old|how many) layers|layers of (?:shingles|roofing)|"
                r"decking condition|condition of (?:the |your )?(?:roof )?deck\w*|"
                r"inspect\w* (?:the |your )?deck\w*",
                r"attic ventilation|ventilation check|attic vent\w*",
                r"storm[- ]damage|hail damage|insurance claims?"),
}


def _estimate_line(t: str, patterns) -> str | None:
    """The wording for one S11 line, or None: every pattern found within
    200 characters of an estimate word."""
    snippets = []
    for pat in patterns:
        found = None
        for m in re.finditer(pat, t, re.I):
            win = t[max(0, m.start() - 200):m.end() + 200]
            if re.search(_ESTIMATE_WORDS, win, re.I):
                found = _snip(t, m.start(), m.end(), pad=40)
                break
        if not found:
            return None
        if found not in snippets:
            snippets.append(found)
    return " / ".join(snippets)


def scan_v214_statements(text: str) -> dict:
    """The Spec v2.14 website statements (C3.3, C4.5, S7, S8, S10-S13),
    each the matched wording or None. Judgment calls (see the run report):
    insurance needs the word 'insured' (not 'uninsured') or 'liability
    insurance' — an 'insurance claims' mention is not a statement that the
    firm is insured; financing excludes rebates; EPA 608 needs '608' next
    to 'EPA'; S11 needs each line near an estimate / installation word."""
    t = text or ""
    insurance = None
    for m in re.finditer(r"\b(?:fully\s+|properly\s+|bonded\s+(?:and|&)\s+)?insured\b"
                         r"|liability insurance|insurance coverage", t, re.I):
        if t[max(0, m.start() - 2):m.start()].lower().endswith("un"):
            continue
        insurance = _snip(t, m.start(), m.end(), pad=50)
        break
    financing = None
    for m in re.finditer(r"\bfinanc(?:ing|e options|e plans?)\b|payment plans?|"
                         r"monthly payments|0% (?:apr|interest)|special financing|"
                         r"synchrony|greensky|wells fargo (?:home projects|financing)|"
                         r"service finance|hearth financing", t, re.I):
        before = t[max(0, m.start() - 20):m.start()].lower()
        if re.search(r"\bno\s+$", before):
            continue
        financing = _snip(t, m.start(), m.end(), pad=50)
        break
    lines_by_trade = {trade: {key: _estimate_line(t, pats) for key, pats in spec}
                      for trade, spec in S11_LINE_PATTERNS.items()}
    visit_by_trade = {}
    for trade, pats in S12_PATTERNS.items():
        hits = []
        for pat in pats:
            hit = _first(pat, t)
            if hit and hit not in hits:
                hits.append(hit)
        visit_by_trade[trade] = hits
    estimate_lines = lines_by_trade["HVAC"]
    sales_visit = visit_by_trade["HVAC"]
    return {
        "insurance": insurance,
        "financing": financing,
        "epa_608": _first(r"EPA[^.;\n]{0,40}608|608[^.;\n]{0,20}EPA", t),
        "rebates": _first(r"(?:utility|energy|federal|tax|oncor|centerpoint|"
                          r"manufacturer)[^.;\n]{0,40}(?:rebates?|tax credits?)|"
                          r"(?:rebates?|tax credits?)[^.;\n]{0,40}(?:utility|energy|"
                          r"federal|tax|25c|inflation reduction)", t),
        "repair_or_replace": _first(r"repair or replace|replace or repair|"
                                    r"when to replace|time to replace|"
                                    r"should (?:i|you) (?:repair|replace)", t),
        # HVAC keys kept for callers that read them directly; the per-trade
        # results are in *_by_trade (S11 / S12 lists, Tim 2026-11-28).
        "estimate_lines": estimate_lines,
        "sales_visit": sales_visit,
        "estimate_lines_by_trade": lines_by_trade,
        "sales_visit_by_trade": visit_by_trade,
        "repair_warranty": _first(r"repair[^.;\n]{0,40}(?:warranty|guarantee)|"
                                  r"(?:warranty|guarantee)[^.;\n]{0,40}repairs?", t),
    }


def scan_text(text: str) -> dict:
    """All the facts the engine needs that can be read from visible text."""
    t = text or ""
    low = t.lower()

    def near(anchor_re: str, words: list, span: int = 200) -> str | None:
        for m in re.finditer(anchor_re, t, re.I):
            lo = max(0, m.start() - 60)
            hi = min(len(t), m.end() + span)
            win = t[lo:hi]
            if all(w.lower() in win.lower() for w in words):
                return " ".join(win.split())
        return None

    # Hours: day names followed (within 60 chars) by a time.
    days_with_time = set()
    hours_snippet = None
    for m in re.finditer(
            r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
            r"mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)\b", t, re.I):
        after = t[m.end():m.end() + 60]
        if TIME_RE.search(after):
            days_with_time.add(m.group(1).lower()[:3])
            if hours_snippet is None:
                hours_snippet = " ".join(t[max(0, m.start() - 20):
                                           m.end() + 120].split())

    # Own-site rating: a star rating with a review count nearby.
    rating, rating_count, rating_text = None, None, None
    for m in RATING_RE.finditer(t):
        val = float(m.group(1))
        window = t[max(0, m.start() - 40):m.end() + 80]
        c = COUNT_RE.search(window)
        if c:
            rating, rating_count = val, int(c.group(1).replace(",", ""))
            rating_text = " ".join(window.split())
            break
        if rating is None:
            rating = val
            rating_text = " ".join(window.split())

    # Diagnostic fee: a dollar figure near a diagnostic / service-call word.
    diag_amount, diag_text, diag_mentioned = None, None, False
    for m in re.finditer(r"diagnostic|service[- ]call|trip fee|dispatch fee",
                         t, re.I):
        diag_mentioned = True
        win = t[max(0, m.start() - 100):m.end() + 200]
        d = re.search(r"\$\s*(\d+(?:\.\d{2})?)", win)
        if d:
            diag_amount = float(d.group(1))
            diag_text = " ".join(win.split())
            break
    if diag_mentioned and diag_text is None:
        m = re.search(r"diagnostic[^.;]{0,120}", t, re.I)
        diag_text = m.group(0).strip() if m else None

    # Free estimates / quote tool.
    fe = re.search(r"free (?:estimate|quote|consultation|in-home estimate)",
                   t, re.I)
    qt = re.search(r"instant quote|online quote|get a quote|request a quote",
                   t, re.I)
    fe_install = fe_repair = False
    fe_text = None
    if fe:
        fe_text = fe.group(0)
        near_install = near(r"free (?:estimate|quote|consultation)",
                            ["install", "replacement"], 200)
        near_repair = near(r"free (?:estimate|quote|consultation)",
                           ["repair"], 200)
        if near_install and not near_repair:
            fe_install, fe_repair = True, False
        elif near_repair and not near_install:
            fe_install, fe_repair = False, True
        else:
            # Generic ("free estimates") or near both: applies to both.
            fe_install = fe_repair = True
        if near_install:
            fe_text = near_install
        elif near_repair:
            fe_text = near_repair
    if qt:
        fe_install = fe_repair = True
        fe_text = (fe_text or qt.group(0))

    # Booking / quote route and next step. The next-step pattern is kept
    # to the firm's own process (we will call you, pick a time slot,
    # confirmation) — a testimonial that says "within 30 minutes of me
    # calling" is a past customer's story, not the booking's next step.
    booking = re.search(
        r"book (?:online|now|service)|schedule (?:online|service|a)|"
        r"request service|contact us|online booking|book a service", t, re.I)
    next_step = re.search(
        r"we'?ll call you[^.;]{0,80}|we will call you[^.;]{0,80}|"
        r"we'?ll confirm[^.;]{0,80}|you'?ll receive[^.;]{0,80}|"
        r"we will contact you[^.;]{0,80}|call you back[^.;]{0,60}|"
        r"confirm your (?:appointment|booking|service)[^.;]{0,60}|"
        r"pick (?:a )?(?:service|time|date)[^.;]{0,60}|"
        r"choose (?:a )?(?:time|date|service)[^.;]{0,60}", t, re.I)
    written_quote = re.search(
        r"written (?:quote|estimate)|quote in writing|flat[- ]rate written|"
        r"upfront pricing|up-front pricing|pricing in writing", t, re.I)
    next_appt = re.search(
        r"same[- ]day|same[- ]night|next available|available today|"
        r"next[- ]morning|next-morning appointments?", t, re.I)
    emergency = re.search(
        r"24/7|24[- ]hour (?:emergency|service)|after-hours emergency|"
        r"emergency (?:service|dispatch|repair)", t, re.I)
    founding = YEAR_RE.search(t)
    bbb = re.search(r"(?:BBB|Better Business Bureau)[^.;\n]{0,80}", t, re.I)
    licence = LICENCE_RE.search(t)

    brands = [b for b in BRANDS if re.search(r"\b" + re.escape(b) + r"\b", t, re.I)]
    systems = [s for s in SYSTEM_TYPES if s in low]

    return {
        "phones": find_phones(t),
        "has_install": bool(re.search(r"\binstall(?:ation|ing|ed|s)?\b|\breplacement\b", t, re.I)),
        "has_repair": bool(re.search(r"\brepair(?:ing|ed|s)?\b", t, re.I)),
        "names_town_zip": (_CUR_TOWN_SLUG in low and _CUR_ZIP in t),
        "brands": brands,
        "system_types": systems,
        "licence": licence.group(0).replace(" ", "") if licence else None,
        "bbb_claim": bbb.group(0).strip() if bbb else None,
        "diagnostic_amount": diag_amount,
        "diagnostic_text": diag_text,
        "diagnostic_mentioned": diag_mentioned,
        "free_estimate_install": fe_install,
        "free_estimate_repair": fe_repair,
        "free_estimate_text": fe_text,
        "quote_tool": bool(qt),
        "booking_text": booking.group(0).strip() if booking else None,
        "next_step": next_step.group(0).strip() if next_step else None,
        "written_quote": written_quote.group(0).strip() if written_quote else None,
        "next_appointment": next_appt.group(0).strip() if next_appt else None,
        "emergency": emergency.group(0).strip() if emergency else None,
        "founding_year": int(founding.group(1)) if founding else None,
        "rating": rating,
        "rating_count": rating_count,
        "rating_text": rating_text,
        "hours_day_by_day": len(days_with_time) >= 2,
        "hours_partial": bool(days_with_time) or ("hours" in low),
        "hours_text": hours_snippet,
        "warranty_lines": scan_warranty(t),
        "warranty_years": scan_warranty_years(t),
        "v214": scan_v214_statements(t),
    }


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------


def site_root(url: str) -> str:
    p = urllib.parse.urlparse(url)
    return "%s://%s" % (p.scheme or "https", p.netloc)


def _page_html(fetch: dict) -> str | None:
    """The raw HTML of a fetched page (initial HTML first, rendered second)."""
    initial = fetch.get("initial_html")
    if initial is not None and initial.accessible and initial.exact:
        return initial.exact
    rendered = fetch.get("rendered")
    if rendered is not None and rendered.accessible and rendered.exact:
        return rendered.exact
    return None


# Facebook page links on the website (Spec v2.21 s.9, S17): page links only,
# not share buttons, plugins, login, groups, events or posts' own paths.
_FB_SKIP = {"sharer", "sharer.php", "share", "share.php", "plugins", "dialog", "tr",
            "login", "login.php", "groups", "events", "hashtag", "policies", "help",
            "privacy", "legal", "watch", "photo.php", "permalink.php", "story.php",
            "home.php", "pages", "business", "ads", "settings", "marketplace", ""}


def facebook_links(html: str | None) -> list:
    """facebook.com page links in a page's HTML (href and content attributes),
    as https://www.facebook.com/<name>/ (or profile.php?id=N / people/<name>/N),
    in the order first seen, without duplicates."""
    out = []
    if not html:
        return out
    for raw in re.findall(r'(?:href|content)=["\']((?:https?:)?//(?:www\.|m\.|web\.|business\.)?'
                          r'facebook\.com/[^"\'\s<>]+)["\']', html, re.I):
        u = re.sub(r"^(?:https?:)?//(?:www\.|m\.|web\.|business\.)?facebook\.com/", "",
                   raw.strip(), flags=re.I)
        u = u.replace("&amp;", "&")
        m = re.match(r"profile\.php\?id=(\d+)", u, re.I)
        if m:
            link = "https://www.facebook.com/profile.php?id=%s" % m.group(1)
        else:
            m = re.match(r"(?:pg/)?people/([^/?#]+)/(\d+)", u, re.I)
            if m:
                link = "https://www.facebook.com/people/%s/%s/" % (m.group(1), m.group(2))
            else:
                first = re.split(r"[/?#]", u)[0]
                if first.lower() in _FB_SKIP or not re.match(r"^[A-Za-z0-9.\-]+$", first):
                    continue
                link = "https://www.facebook.com/%s/" % first
        if link.lower() not in {x.lower() for x in out}:
            out.append(link)
    return out


def fetch_firm_pages(firm: dict, website_url: str, notes: list) -> dict:
    """Fetch the homepage, the town service page, and a linked warranty
    page (if any). Returns the pages, their scans, and the C7 facts."""
    out = {"website_url": website_url, "site_root": site_root(website_url)}
    # If the recorded URL already is a town service page (town name in the
    # URL), it is the service page and the site root is the homepage.
    recorded_is_town_page = (_CUR_TOWN_SLUG in website_url.lower()
                             or _CUR_TOWN_HYPHEN in website_url.lower())
    if recorded_is_town_page:
        service_url = website_url
        home_url = site_root(website_url) + "/"
    else:
        home_url = website_url
        service_url = None
    out["home_url"] = home_url

    home = F.fetch_website(home_url)
    out["home_fetch"] = home
    if home.get("initial_via_fallback"):
        notes.append("Homepage %s direct fetch refused (PROXY-REFUSED); "
                     "read via the page-text service fallback. M2 and M4 "
                     "are Not accessible (raw HTML not read)."
                     % home_url)
    home_html = _page_html(home)
    out["home_html"] = home_html
    home_text = home.get("text") or ""
    out["home_text"] = home_text
    out["home_scan"] = scan_text(home_text)
    site_name, method = site_name_from_html(
        home_html or "", home_url, firm["name"])
    out["site_name"], out["site_name_method"] = site_name, method
    if not home.get("text"):
        _rend = home.get("rendered")
        _rend_note = (
            "rendered read: %s" % (_rend.reason or "no reason recorded")
            if _rend is not None else
            "rendered read not attempted (initial HTML already provided text)")
        notes.append("Homepage %s returned no readable text (initial HTML: %s; "
                     "%s)."
                     % (home_url,
                        (home.get("initial_html").reason
                         if home.get("initial_html") else "unknown"),
                        _rend_note))

    if service_url is None and home_html:
        service_url = find_service_page(home_html, home_url)
        if service_url:
            notes.append("Town service page found from a homepage link: %s"
                         % service_url)
    out["service_url"] = service_url
    if service_url and service_url.rstrip("/") != home_url.rstrip("/"):
        svc = F.fetch_website(service_url)
        out["service_fetch"] = svc
        if svc.get("initial_via_fallback"):
            notes.append("Service page %s direct fetch refused "
                         "(PROXY-REFUSED); read via the page-text service "
                         "fallback." % service_url)
        svc_html = _page_html(svc)
        out["service_html"] = svc_html
        svc_text = svc.get("text") or ""
        out["service_text"] = svc_text
        out["service_scan"] = scan_text(svc_text)
        if not svc.get("text"):
            notes.append("Service page %s returned no readable text."
                         % service_url)
    else:
        out["service_fetch"] = home
        out["service_html"] = home_html
        out["service_text"] = home_text
        out["service_scan"] = out["home_scan"]
        if service_url is None:
            notes.append("No separate %s service page found; the "
                         "homepage is the page checked for C2 and M4." % TOWN)

    # The service-area page for C2 is the town page when it exists,
    # otherwise the homepage (the page that names the town+ZIP, if any).
    if service_url and service_url.rstrip("/") != home_url.rstrip("/"):
        out["c2_url"] = service_url
        out["c2_scan"] = out["service_scan"]
        out["c2_html"] = out["service_html"]
    else:
        out["c2_url"] = home_url
        out["c2_scan"] = out["home_scan"]
        out["c2_html"] = home_html

    # A linked warranty page, if the homepage links to one.
    warranty_url = None
    warranty_text = ""
    if home_html:
        for href in re.findall(r'href=["\']([^"\']+)["\']', home_html, re.I):
            if "warranty" in href.lower():
                cand = _safe_urljoin(home_url, href.strip())
                if urllib.parse.urlparse(cand).netloc == \
                        urllib.parse.urlparse(home_url).netloc:
                    warranty_url = cand
                    break
    if warranty_url:
        ev = F.fetch_url(warranty_url)
        if ev.accessible and ev.exact:
            warranty_text = F.html_to_text(ev.exact)
            notes.append("Warranty page fetched: %s" % warranty_url)
        else:
            notes.append("Warranty page linked but not readable: %s (%s)"
                         % (warranty_url, ev.reason))
    out["warranty_url"] = warranty_url
    out["warranty_text"] = warranty_text

    # A linked contact page, if the homepage links to one — the booking
    # route's next step is usually described there, not on the homepage.
    contact_url = None
    contact_text = ""
    if home_html:
        for href in re.findall(r'href=["\']([^"\']+)["\']', home_html, re.I):
            if "contact" in href.lower():
                cand = _safe_urljoin(home_url, href.strip())
                if urllib.parse.urlparse(cand).netloc == \
                        urllib.parse.urlparse(home_url).netloc:
                    contact_url = cand
                    break
    if contact_url:
        ev = F.fetch_url(contact_url)
        if ev.accessible and ev.exact:
            contact_text = F.html_to_text(ev.exact)
            out["contact_html"] = ev.exact
            notes.append("Contact page fetched: %s" % contact_url)
        else:
            notes.append("Contact page linked but not readable: %s (%s)"
                         % (contact_url, ev.reason))
    out["contact_url"] = contact_url
    out["contact_text"] = contact_text

    # Service-area, location and ZIP-list pages (Spec v2.15 s.6.2, S14).
    out["area_pages"] = find_area_pages(
        home_html, home_url, notes,
        already={home_url, service_url, warranty_url, contact_url}) if home_html else []
    out["area_pages_failed"] = sum(1 for n in notes if n.startswith("Area page linked but not readable"))

    # Linked Privacy Policy and Terms pages, if the homepage links to
    # them — the do-not-harvest check (Spec s.4.2) searches the footer,
    # Privacy Policy, Terms of Use, Contact page, and any anti-spam page.
    def _linked_page(keywords):
        if not home_html:
            return None, ""
        for href in re.findall(r'href=["\']([^"\']+)["\']', home_html, re.I):
            if any(k in href.lower() for k in keywords):
                cand = _safe_urljoin(home_url, href.strip())
                if urllib.parse.urlparse(cand).netloc == \
                        urllib.parse.urlparse(home_url).netloc:
                    return cand, href
        return None, ""

    privacy_url, _ = _linked_page(("privacy",))
    privacy_text = ""
    if privacy_url:
        ev = F.fetch_url(privacy_url)
        if ev.accessible and ev.exact:
            privacy_text = F.html_to_text(ev.exact)
            notes.append("Privacy Policy page fetched: %s" % privacy_url)
        else:
            notes.append("Privacy Policy page linked but not readable: %s (%s)"
                         % (privacy_url, ev.reason))
    out["privacy_url"] = privacy_url
    out["privacy_text"] = privacy_text

    terms_url, _ = _linked_page(("terms", "terms-of-use", "terms-of-service"))
    terms_text = ""
    if terms_url:
        ev = F.fetch_url(terms_url)
        if ev.accessible and ev.exact:
            terms_text = F.html_to_text(ev.exact)
            notes.append("Terms page fetched: %s" % terms_url)
        else:
            notes.append("Terms page linked but not readable: %s (%s)"
                         % (terms_url, ev.reason))
    out["terms_url"] = terms_url
    out["terms_text"] = terms_text

    # Machine readability, from the site root (never the page URL).
    root = out["site_root"]
    out["robots"] = F.fetch_robots_txt(root)
    out["sitemap"] = F.fetch_sitemap(root, out["robots"])
    out["llms"] = F.fetch_llms_txt(root)

    # M2: key facts in the initial HTML, homepage and service page.
    def m2_for(fetch):
        # A page read via the page-text fallback is rendered text, not raw
        # HTML, so M2 cannot be checked on it — Not accessible, not Missing.
        if fetch.get("initial_via_fallback"):
            return {"accessible": False,
                    "reason": "initial HTML not read directly "
                    "(PROXY-REFUSED); page-text fallback is rendered text, "
                    "not raw HTML"}
        initial = fetch.get("initial_html")
        if initial is None or not initial.accessible or not initial.exact:
            return {"accessible": False,
                    "reason": "initial HTML could not be read"}
        return F.key_facts_in_html(initial.exact)

    out["home_m2"] = m2_for(home)
    out["service_m2"] = m2_for(out["service_fetch"])

    # M4: JSON-LD on the homepage and on the service page (both-pages rule).
    visible = {"name": site_name} if site_name else None
    out["home_json_ld"] = F.parse_json_ld(home_html or "", visible)
    if service_url and service_url.rstrip("/") != home_url.rstrip("/"):
        out["service_json_ld"] = F.parse_json_ld(
            out["service_html"] or "", visible)
    else:
        out["service_json_ld"] = None
    # M4: JSON-LD needs the raw HTML. A page read via the page-text
    # fallback is rendered text, not raw HTML, so its JSON-LD cannot be
    # checked — Not accessible, not Missing. (The both-pages rule means
    # M4 is Not accessible if either page used the fallback.)
    _fallback_reason = ("initial HTML not read directly (PROXY-REFUSED); "
                        "page-text fallback is rendered text, not raw HTML")
    if home.get("initial_via_fallback"):
        out["home_json_ld"] = {"accessible": False,
                               "reason": _fallback_reason}
    _svc_fetch = out["service_fetch"]
    if _svc_fetch is not home and _svc_fetch.get("initial_via_fallback"):
        out["service_json_ld"] = {"accessible": False,
                                  "reason": _fallback_reason}
    return out


PLACES_CLI = "/opt/hatch/bin/places"


def listing_from_sweep(rec: dict) -> dict:
    """A Meta place record from the weekly Meta place sweep
    (staging.meta_places, attached to the firm by firm_registry.py as
    meta_place_record). The sweep is read inside Muse, where the places
    tool exists, and loaded into the database; the server reads it from
    there. The sweep keeps no description, hours or links other than the
    website, so those stay empty."""
    cats = list(rec.get("categories") or [])
    website = rec.get("website")
    listing = {
        "place_id": rec.get("place_id"),
        "name": rec.get("name"),
        "address": {"street": rec.get("street"), "city": rec.get("city"),
                    "state": rec.get("state"), "zip": rec.get("zip")},
        "city": (rec.get("city") or "").strip(),
        "phone": rec.get("phone"),
        "rating": rec.get("average_rating"),
        "rating_count": rec.get("number_of_ratings"),
        "rating_local_count": rec.get("number_of_local_ratings"),
        "categories": cats,
        "description": "",
        "opening_hours": [],
        "is_permanently_closed": rec.get("permanently_closed"),
        "is_temporarily_closed": rec.get("temporarily_closed"),
        "links": {"website": website} if website else {},
        "website_link": website,
        "source": "Meta place sweep %s (read %s)" % (rec.get("sweep_id"),
                                                     rec.get("read_at")),
    }
    listing["text"] = " ".join(cats).strip()
    listing["scan"] = scan_text(listing["text"])
    listing["yelp_url"] = None
    return listing


def fetch_listing(place_id: str | None, notes: list,
                  sweep: dict | None = None) -> dict | None:
    """The Meta place record, or None. Read live through the Places CLI
    where it exists (inside Muse); otherwise (the Railway server) from the
    latest Meta place sweep record the firm registry attached (sweep)."""
    if not os.path.exists(PLACES_CLI):
        if sweep:
            return listing_from_sweep(sweep)
        if place_id:
            notes.append("Places record %s not readable: the places tool is "
                         "not on this server and the latest Meta place sweep "
                         "did not return this place." % place_id)
        return None
    if not place_id:
        if sweep:
            return listing_from_sweep(sweep)
        return None
    res = F.places_details(place_id)
    if not res.get("accessible"):
        notes.append("Places record %s not readable: %s"
                     % (place_id, res.get("reason", "")))
        return None
    record = res.get("record") or {}
    det = record.get("details") or record
    links = {l.get("type"): l.get("url") for l in det.get("links", [])}
    rating = det.get("rating") or {}
    addr = det.get("address") or {}
    cats = [c.get("display_name") for c in det.get("categories", []) if c.get("display_name")]
    desc = det.get("description") or ""
    listing = {
        "place_id": place_id,
        "name": det.get("name"),
        "address": addr,
        "city": (addr.get("city") or "").strip(),
        "phone": (det.get("phone_numbers") or {}).get("display_number"),
        "rating": rating.get("avg_rating"),
        "rating_count": rating.get("num_rating"),
        "rating_local_count": rating.get("num_local_rating"),
        "categories": cats,
        "description": desc,
        "opening_hours": det.get("opening_hours") or [],
        "is_permanently_closed": det.get("is_permanently_closed"),
        "is_temporarily_closed": det.get("is_temporarily_closed"),
        "links": links,
        "website_link": links.get("website"),
    }
    listing["text"] = " ".join([desc, " ".join(cats)]).strip()
    listing["scan"] = scan_text(listing["text"])
    listing["yelp_url"] = links.get("yelp")
    return listing


# ---------------------------------------------------------------------------
# Evidence assembly
# ---------------------------------------------------------------------------


def _bbb_evidence(firm_name: str, notes: list) -> dict:
    """The BBB link for the C3.2 suggestion (Spec v2.19 s.6.3, Tim
    2026-12-11). bbb.org and BBB data are not read: the firm's BBB profile
    address is taken from a public web search, used only when its name,
    town and HVAC category match the firm (find_bbb_profile_url), and
    otherwise a bbb.org search link is built from the firm's name and
    town without fetching it."""
    from urllib.parse import quote_plus
    search_url = ("https://www.bbb.org/search?find_country=USA&find_text=%s"
                  "&find_loc=%s" % (quote_plus(firm_name),
                                    quote_plus("%s, TX" % TOWN)))
    try:
        profile_url = F.find_bbb_profile_url(firm_name, TOWN)
    except Exception as exc:  # a failed web search only loses the exact link
        notes.append("BBB profile web search failed for %s: %s" % (firm_name, exc))
        profile_url = ""
    notes.append("BBB link (C3.2, not read): %s" % (profile_url or search_url))
    return {"profile_url": profile_url, "search_url": search_url}


def _reviews_evidence(reviews_ev: dict) -> dict:
    """The C1.3 evidence shape from the Google/Yelp reader's review
    source (Birdeye preferred, the firm's own reviews page as fallback).
    The engine reads accessible / recurring_pattern / single_cluster;
    the source URL and method ride in the evidence note via the notes."""
    if not reviews_ev.get("accessible"):
        return {"accessible": False,
                "reason": reviews_ev.get("reason", "no review source readable")}
    return {"accessible": True,
            "recurring_pattern": reviews_ev.get("recurring_pattern"),
            "single_cluster": reviews_ev.get("single_cluster"),
            "reviews_read": reviews_ev.get("reviews_read"),
            "source": reviews_ev.get("source"),
            "url": reviews_ev.get("url"),
            "curated": bool(reviews_ev.get("curated"))}


# ---------------------------------------------------------------------------
# Delivery check (Spec s.4.2) — delivery only, never scored
# ---------------------------------------------------------------------------

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# Addresses that are not a business contact (role/abuse accounts).
NON_BUSINESS_LOCAL = {"noreply", "donotreply", "no-reply", "abuse",
                      "postmaster", "mailer-daemon", "unsubscribe"}

# Do-not-harvest wording (Spec v2.28 s.4.2 item 4). Four types:
# 'prohibiting' (a term prohibiting harvesting or unsolicited email) and
# 'address-notice' (the site will not give/sell/transfer email addresses
# or contact details) BAR advertising email to an address AI Sharc
# collected automatically from that site; 'privacy-only' (general privacy
# wording, the "Do Not Sell or Share My Personal Information" link, SMS
# consent) is recorded but does not bar it; 'none'.
PROHIBITING_PATTERNS = (
    r"do not harvest",
    r"harvest(?:ing)?[^.]{0,80}prohibit",
    r"prohibit[^.]{0,80}harvest",
    r"do not (?:use|send)[^.]{0,80}unsolicited",
    r"unsolicited[^.]{0,80}(?:prohibit|not permitted|may not|is not allowed)",
    r"no unsolicited (?:commercial )?email",
    r"do not send[^.]{0,80}unsolicited",
)
ADDRESS_NOTICE_PATTERNS = (
    r"(?:will not|won't|do not|don't|never|not)\s+(?:give|sell|transfer|share|rent|disclose|trade|lease)[^.]{0,80}(?:e-?mail|contact (?:details|information))",
    r"(?:e-?mail address(?:es)?|contact (?:details|information))[^.]{0,80}(?:will not|won't|never|not)\s+be\s+(?:given|sold|transferred|shared|rented|disclosed|traded|leased)",
)
PRIVACY_ONLY_PATTERNS = (
    r"will not (?:give|sell|transfer|share|disclose)[^.]{0,80}(?:address|email|information)",
    r"do not sell[^.]{0,80}(?:personal )?(?:information|data)",
    r"we do not (?:sell|share|rent)[^.]{0,40}(?:your )?(?:personal )?(?:information|data)",
    r"will never (?:sell|share|give)[^.]{0,80}(?:address|information)",
    r"do not sell or share my personal information",
    r"(?:sms|text message|mobile)[^.]{0,80}(?:consent|opt-in)[^.]{0,80}(?:not|never)\s+(?:be\s+)?(?:sold|shared)",
)
CAN_SPAM_STYLE_PATTERNS = PRIVACY_ONLY_PATTERNS   # name before v2.28
BARRING_NOTICES = ("prohibiting", "address-notice")
POSTAL_ADDRESS = "PO Box 1622, Coppell, TX 75019"   # Spec v2.28 s.4.2 (Tim 2026-12-17)


def _cf_decode(hexstr: str) -> str:
    """Decode a Cloudflare email-protection string: the first byte is the key, each next byte XOR the key."""
    try:
        key = int(hexstr[:2], 16)
        return "".join(chr(int(hexstr[i:i + 2], 16) ^ key) for i in range(2, len(hexstr), 2))
    except ValueError:
        return ""


def _cf_emails(html: str) -> list:
    """Addresses shown to visitors but scrambled in the page code by Cloudflare's email protection
    (data-cfemail="..." or /cdn-cgi/l/email-protection#...). 19 Dec 2026: Space City Mechanical's
    admin@ address was missed. The address is published for visitors, so it counts as a click-to-email link."""
    out = []
    for m in re.finditer(r'data-cfemail=["\']([0-9a-fA-F]+)["\']|/cdn-cgi/l/email-protection#([0-9a-fA-F]+)', html or ""):
        addr = _cf_decode(m.group(1) or m.group(2))
        out += [a for a in _find_emails(addr) if a not in out]
    return out


def _mailto_emails(html: str) -> list:
    """Addresses in click-to-email (mailto:) links (Spec v2.28 s.4.2 item 1), including Cloudflare-protected ones."""
    out = list(_cf_emails(html))
    for m in re.finditer(r'href=["\']\s*mailto:([^"\'?]+)', html or "", re.I):
        addr = urllib.parse.unquote(m.group(1)).strip()
        out += [a for a in _find_emails(addr) if a not in out]
    return out


def _jsonld_emails(html: str) -> list:
    """The "email" values in the page's JSON-LD blocks (Spec v2.28 s.4.2 item 1)."""
    out = []
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>',
                            html or "", re.S | re.I):
        try:
            data = json.loads(block.strip())
        except (ValueError, TypeError):
            continue

        def walk(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k.lower() == "email" and isinstance(v, str):
                        for a in _find_emails(v.replace("mailto:", "")):
                            if a not in out:
                                out.append(a)
                    else:
                        walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(data)
    return out


def _find_emails(text: str) -> list:
    """Business contact emails in a block of text, in order, de-duplicated."""
    seen, out = set(), []
    for m in EMAIL_RE.finditer(text or ""):
        addr = m.group(0).lower()
        local = addr.split("@")[0]
        if local in NON_BUSINESS_LOCAL:
            continue
        if addr not in seen:
            seen.add(addr)
            out.append(addr)
    return out


def _notice_search(text: str, patterns) -> str:
    """The exact wording around the first matching notice pattern, or ''."""
    flat = " ".join((text or "").split())
    for pat in patterns:
        m = re.search(pat, flat, re.I)
        if m:
            start = max(0, m.start() - 60)
            end = min(len(flat), m.end() + 140)
            return flat[start:end].strip()
    return ""


def check_delivery(pages, firm: dict, run_date: str) -> dict:
    """The do-not-harvest check (Spec s.4.2), one record per audit.
    Delivery only: it never changes an Item, Category score, Grade,
    or High Priority count, and it is never shown on a
    card. A firm is never penalised for protecting its email address.

    Sources searched, in order: the website footer (homepage text), the
    Contact page, the Privacy Policy, and the Terms page. Collection
    method is recorded honestly: the harness reads pages automatically,
    so it is automated extraction.
    """
    home_text = (pages or {}).get("home_text") or ""
    contact_text = (pages or {}).get("contact_text") or ""
    privacy_text = (pages or {}).get("privacy_text") or ""
    terms_text = (pages or {}).get("terms_text") or ""
    contact_url = (pages or {}).get("contact_url")
    privacy_url = (pages or {}).get("privacy_url")
    terms_url = (pages or {}).get("terms_url")
    home_url = (pages or {}).get("home_url")

    home_html = (pages or {}).get("home_html") or ""
    contact_html = (pages or {}).get("contact_html") or ""

    # Where each address was found (Spec v2.28 s.4.2.1 source_type), in
    # the s.4.2 order. A mailto link or structured-data email counts as
    # part of the page it is on.
    sources = []

    def add(emails, source_type, url):
        for e in emails:
            if not any(x["email"] == e for x in sources):
                sources.append({"email": e, "source_type": source_type,
                                "source_url": url or ""})

    contact_text_emails = _find_emails(contact_text)
    contact_mailto = _mailto_emails(contact_html)
    home_text_emails = _find_emails(home_text)
    home_mailto = _mailto_emails(home_html)
    home_ld = _jsonld_emails(home_html) + [e for e in _jsonld_emails(contact_html)]
    add(contact_text_emails, "website contact page", contact_url)
    add(contact_mailto, "website click-to-email link", contact_url)
    add(home_text_emails, "website footer", home_url)
    add(home_mailto, "website click-to-email link", home_url)
    add(home_ld, "website structured data", home_url)
    add(_find_emails(privacy_text), "website other page", (pages or {}).get("privacy_url"))
    add(_find_emails(terms_text), "website other page", (pages or {}).get("terms_url"))

    contact_emails = list(dict.fromkeys(contact_text_emails + contact_mailto))
    footer_emails = list(dict.fromkeys(home_text_emails + home_mailto + home_ld))
    all_emails = [x["email"] for x in sources]

    # Primary email address (Spec s.4.2, decided order, no discretion).
    # Rule 1 needs a listing email, which the runner's listing extracts
    # do not carry — recorded as not applicable in this run.
    primary_email = ""
    primary_source = ""
    if len(contact_emails) == 1:
        primary_email, primary_source = contact_emails[0], contact_url
    elif len(contact_emails) > 1:
        primary_email, primary_source = "Multiple", contact_url
    elif len(footer_emails) == 1:
        primary_email, primary_source = footer_emails[0], home_url
    elif len(footer_emails) > 1:
        primary_email, primary_source = "Multiple", home_url
    else:
        primary_email, primary_source = "None", ""

    # Do-not-harvest notice: search footer, Privacy, Terms, Contact.
    # The footer/homepage text is searched first; Privacy and Terms next.
    notice_sources = [(home_text, home_url, "footer/homepage"),
               (privacy_text, privacy_url, "Privacy Policy"),
               (terms_text, terms_url, "Terms"),
               (contact_text, contact_url, "Contact page")]
    found = {}
    for text, url, label in notice_sources:
        if not text:
            continue
        for kind, pats in (("prohibiting", PROHIBITING_PATTERNS),
                           ("address-notice", ADDRESS_NOTICE_PATTERNS),
                           ("privacy-only", PRIVACY_ONLY_PATTERNS)):
            if kind not in found:
                hit = _notice_search(text, pats)
                if hit:
                    found[kind] = (hit, url or label)
    notice_type = next((k for k in ("prohibiting", "address-notice", "privacy-only")
                        if k in found), "none")
    notice_wording, notice_page = found.get(notice_type, ("", ""))

    # Decision rule (Spec v2.28 s.4.2). Advertising email may be sent only
    # to a single Primary email, with no barring notice, meeting CAN-SPAM
    # (postal address PO Box 1622, Coppell, TX 75019, from 2026-12-17).
    # Opt-outs live on the firm record (Firm emails, s.4.2.1), not here.
    email_found = bool(all_emails)
    if not email_found:
        route = "website verification only"
        route_reason = "no published business email found"
    elif notice_type in BARRING_NOTICES:
        route = "website verification only"
        route_reason = ("%s do-not-harvest notice found (address collected "
                        "automatically)" % notice_type)
    elif primary_email in ("Multiple", "None", ""):
        route = "website verification only"
        route_reason = "no single Primary email address (s.4.2 rule 4)"
    else:
        route = "advertising email allowed"
        route_reason = ("Primary email, no barring notice, CAN-SPAM can be met "
                        "(postal address %s); sent through Wishpond, subject to "
                        "opt-outs on the firm record" % POSTAL_ADDRESS)
    return {
        "firm_id": firm["firm_id"],
        "firm": firm["name"],
        "date_checked": run_date,
        "published_business_email": (
            primary_email if primary_email not in ("Multiple", "None")
            else (all_emails[0] if all_emails else "None")),
        "emails_found": all_emails,
        "primary_email": primary_email,
        "primary_email_source": primary_source or "",
        "primary_email_rule": ("Rule 1 (Contact + listing match) not "
                               "applicable — listing extracts carry no email; "
                               "Rule 2 (Contact page sole email) / Rule 3 "
                               "(footer sole email) / Rule 4 (Multiple/None) "
                               "applied as written"),
        "collection_method": "automated extraction (harness page read)",
        "do_not_harvest_notice_present": "Yes" if notice_type != "none" else "No",
        "notice_wording": notice_wording,
        "notice_wording_page": notice_page or "",
        "notice_type": notice_type,
        "email_sources": sources,
        "can_spam_requirements_met": "Yes",
        "can_spam_note": ("Postal address %s; unsubscribe through Wishpond, "
                          "honoured within 10 business days" % POSTAL_ADDRESS),
        "delivery_route": route,
        "delivery_route_reason": route_reason,
        "note": ("Delivery Check is internal only, not scored, and does not "
                 "change the grade. Published email: %s. Notice: %s. Route: %s (%s)."
                 % (primary_email, notice_type, route, route_reason)),
    }


def _ld_area_served(html: str) -> list:
    """Every areaServed value (as text) in the page's JSON-LD blocks."""
    out = []

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "areaServed":
                    out.append(json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v)
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for m in re.finditer(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
                         html or "", re.I | re.S):
        try:
            walk(json.loads(m.group(1).strip()))
        except (ValueError, TypeError):
            continue
    return out


def area_evidence(pages: dict | None, no_site: str) -> dict:
    """Spec v2.15: C2.1 on any page read (s.6.2), S14 location page and S15
    service area in structured data and llms.txt (s.4.3 rule 8)."""
    if not pages:
        reason = no_site or "no readable website"
        return {"c21": {"pages_read": []},
                "s14": {"accessible": False, "reason": reason},
                "s15": {"accessible": False, "reason": reason}}
    town_low, zip_ = _CUR_TOWN_SLUG, _CUR_ZIP
    read = []   # (url, text, html)
    for url_key, text_key, html_key in (("c2_url", None, "c2_html"),
                                        ("home_url", "home_text", "home_html"),
                                        ("service_url", "service_text", "service_html"),
                                        ("contact_url", "contact_text", None),
                                        ("warranty_url", "warranty_text", None)):
        url = pages.get(url_key)
        if not url or any(url == r[0] for r in read):
            continue
        html = pages.get(html_key) or "" if html_key else ""
        text = pages.get(text_key) if text_key else F.html_to_text(html)
        read.append((url, text or "", html))
    for ap in pages.get("area_pages") or []:
        if not any(ap["url"] == r[0] for r in read):
            read.append((ap["url"], ap["text"], ap["html"]))
    c21 = {"pages_read": [r[0] for r in read]}
    for url, text, _h in read:
        if town_low in text.lower() and zip_ in text:
            c21["found_url"] = url
            break
    # S14: the ZIP or an area name in the page title or main heading, with the town.
    heads = [zip_] + area_terms("area_name")
    s14 = {"accessible": True, "terms": heads}
    for url, text, html in read:
        title, h1 = _title_and_h1(html) if html else ("", "")
        head = (title + " " + h1).lower()
        hit = next((t for t in heads if t and t.lower() in head), None)
        if hit and town_low in (head + " " + text.lower()):
            s14.update(url=url, title=title or h1, term=hit)
            break
    # S15: areaServed in the JSON-LD, or the llms.txt, names the ZIP or an area name.
    s15 = {"accessible": True}
    names = [zip_] + area_terms("area_name")
    sources = []
    for url, _t, html in read:
        for v in _ld_area_served(html):
            sources.append(("areaServed on %s" % url, v))
    llms = pages.get("llms") or {}
    if llms.get("body"):
        sources.append(("llms.txt (%s)" % llms.get("url", ""), llms["body"]))
    for where, v in sources:
        hit = next((n for n in names if n and n.lower() in v.lower()), None)
        if hit:
            s15.update(found=hit, where=where, source=where)
            break
        if town_low in v.lower() and not s15.get("town_only"):
            s15.update(town_only=where, source=where)
    return {"c21": c21, "s14": s14, "s15": s15}


def build_evidence(firm: dict, disc: dict, run_date: str) -> tuple:
    """Fetch everything for one firm and assemble the engine's evidence
    dict, a source-URL map per row, and a list of notes.

    Returns (evidence, source_map, notes, pages, listing, google_yelp).
    """
    # Point every town-dependent check at this firm's town (study runs:
    # town/zip come from the firm record; the original 19-firm
    # records carry no town, so the Coppell module defaults stand).
    set_town_context(firm.get("town") or TOWN,
                     firm.get("town_zip") or ZIP)
    notes = []
    firm_id = firm["firm_id"]
    website_url = with_scheme(disc.get("website", firm.get("website")))
    place_id = disc.get("place_id", firm.get("meta_place_id"))
    sweep = firm.get("meta_place_record")
    if sweep and not place_id:
        place_id = sweep.get("place_id")
    if disc:
        notes.append("Discovery: %s" % disc.get("source", ""))
        if disc.get("place_note"):
            notes.append("Discovery note: %s" % disc["place_note"])

    pages = None
    listing = fetch_listing(place_id, notes, sweep)
    if listing and listing.get("source"):
        notes.append("Meta place read from the %s." % listing["source"])
    if listing:
        notes.append("Listing: Meta place %s — %s, %s, phone %s, rating %s"
                     % (place_id, listing["name"], listing["city"],
                        listing["phone"], listing["rating"]))
        if listing["website_link"] and website_url and \
                site_root(listing["website_link"]) != site_root(website_url):
            notes.append("Listing website %s differs from the website used "
                         "%s (different site root)."
                         % (listing["website_link"], website_url))
    else:
        notes.append("No Meta listing readable for this firm "
                     "(place_id %s)." % (place_id or "none"))

    if website_url:
        pages = fetch_firm_pages(firm, website_url, notes)
        F.polite_sleep()
    else:
        notes.append("No firm website found — NO-WEBSITE (firm side): the "
                     "firm is scored from its listings, capped at D and "
                     "flagged No readable website (Spec v2.14 s.5).")
        ws = firm.get("website_search") or {}
        if ws:
            # Spec v2.30 change 1: the minimum discovery set (s.5) was run by the website search.
            notes.append("Website search of %s: %d Brave searches, %s." % (
                ws.get("date"), ws.get("searches") or 0, ws.get("outcome")))
            if ws.get("directory_listings"):
                notes.append("Directory listings found for the firm (not its website): %s."
                             % ", ".join(ws["directory_listings"][:5]))

    # --- Google / Yelp (evidence layer, re-run r2) ----------------------
    # The Yelp URL comes from the Meta place record's links, else a web
    # search; the page is read with the browser page-text service. Google
    # has no independent read on the available routes (see google_yelp).
    gy = GY.collect(firm, disc, listing,
                    pages["home_html"] if pages else "",
                    pages["home_url"] if pages else "", run_date,
                    town=TOWN)
    yelp = gy["yelp"]
    if yelp.get("accessible") and yelp.get("yelp_api"):
        # Yelp Places API read: only the business ID and link are written
        # (Tim, 2026-12-09); the figures stay in memory for the Items.
        notes.append("Yelp: %s — Yelp business ID %s, found by %s; Yelp's "
                     "figures are not stored (Yelp API terms)"
                     % (yelp["url"], yelp.get("yelp_business_id"),
                        yelp.get("found_by", "")))
        # Spec v2.26 s.4 rule 4: the API outcome and reason (no figures).
        notes.append("Yelp API outcome: %s%s" % (
            yelp.get("api_reason") or "found",
            ("; other listings: %s" % ", ".join(yelp["duplicates"]))
            if yelp.get("duplicates") else ""))
    elif yelp.get("accessible"):
        notes.append("Yelp: %s — %s, %s, phone %s, rating %s on %s reviews "
                     "(%s); install=%s repair=%s; categories: %s"
                     % (yelp["url"], yelp["name"], yelp["address"],
                        yelp["phone"], yelp["rating"], yelp["count"],
                        yelp.get("found_by", ""), yelp["has_install"],
                        yelp["has_repair"],
                        ", ".join(yelp["categories"]) or "none"))
        if yelp.get("founding_year_field") or yelp.get("founding_year_bio"):
            notes.append("Yelp founding years (NOT fed to C6.2 — flagged "
                         "for a human decision): field=%s, bio=%s"
                         % (yelp.get("founding_year_field"),
                            yelp.get("founding_year_bio")))
    else:
        notes.append("Yelp: not readable — %s" % yelp.get("reason", ""))
    reviews_ev = gy["reviews"]
    if reviews_ev.get("accessible"):
        notes.append("Reviews (%s): %s — %d reviews read, %d negative, "
                     "recurring=%s, single cluster=%s"
                     % (reviews_ev["source"], reviews_ev.get("url"),
                        reviews_ev.get("reviews_read"),
                        reviews_ev.get("negative_count"),
                        reviews_ev.get("recurring_pattern"),
                        reviews_ev.get("single_cluster")))
        if reviews_ev.get("curated"):
            notes.append("Reviews source is the firm's own reviews page "
                         "(republishing Google reviews; firm-curated).")
        if not reviews_ev.get("dates_shown", True):
            notes.append("Review extract shows no per-review dates or star "
                         "ratings; the pattern check is keyword-based on "
                         "the latest reviews shown.")
    else:
        notes.append("Reviews: not readable — %s" % reviews_ev.get("reason", ""))

    # --- Website access (Spec v2.14 s.4.1.1, s.5) -----------------------
    # The engine decides ok / No readable website / unverified from these
    # fields (engine.website_access). reason is the Inability to Access
    # Website Reason code recorded for the initial read (e.g. DEAD,
    # CERT-INVALID, PROXY-REFUSED, BLOCKED) or JS-ONLY from the page read
    # (initial HTML returned with no body text and the rendered read also
    # failed); rendered_reason is the rendered read's code (PROXY-REFUSED
    # means the rendered method did not decide, so the audit is unverified).
    website_ev = _website_access_evidence(pages, website_url, firm)
    access_outcome, access_reason = website_access(website_ev)
    use_site = access_outcome == "ok"
    if access_outcome == "no_readable_website":
        notes.append("No readable website (%s): website-only Items fail and "
                     "earn 0 points; listing-based Items are scored from the "
                     "listings; grade capped at D (Spec v2.14 s.5)."
                     % access_reason)

    # --- combined scans -------------------------------------------------
    # For a firm flagged No readable website nothing read from the site
    # (a parking page, another business's content) feeds a listing Item.
    blank = scan_text("")
    home_scan = pages["home_scan"] if pages and use_site else blank
    svc_scan = pages["service_scan"] if pages and use_site else blank
    c2_scan = pages["c2_scan"] if pages and use_site else blank
    w_scan = scan_text(pages["warranty_text"]) \
        if pages and use_site and pages["warranty_text"] else blank
    contact_scan = scan_text(pages["contact_text"]) \
        if pages and use_site and pages["contact_text"] else blank
    listing_scan = listing["scan"] if listing else blank
    site_pages = bool(pages) and use_site
    trade = TRADE_NAMES.get(derive_trade(firm), "HVAC")
    # Pricing facts may sit on any of the firm's pages. Copy the service
    # scan (do not mutate it — C2 reads the service page only).
    price_scan = dict(svc_scan)
    for extra in (home_scan, w_scan, contact_scan):
        for key in ("diagnostic_amount", "diagnostic_text",
                    "diagnostic_mentioned", "free_estimate_install",
                    "free_estimate_repair", "free_estimate_text",
                    "quote_tool", "booking_text", "next_step",
                    "written_quote", "next_appointment", "emergency"):
            if not price_scan.get(key) and extra.get(key):
                price_scan[key] = extra[key]
    # Pages read for the v2.14 website-statement Items and suggestions.
    page_scans = []
    if site_pages:
        page_scans.append((pages["home_url"], home_scan))
        if pages["service_url"] and svc_scan is not home_scan:
            page_scans.append((pages["service_url"], svc_scan))
        if pages["warranty_text"]:
            page_scans.append((pages["warranty_url"], w_scan))
        if pages["contact_text"]:
            page_scans.append((pages["contact_url"], contact_scan))
    pages_read = [u for u, _s in page_scans if u]

    def _statement(key):
        """(wording, url) of the first page read that states it."""
        for url, scan in page_scans:
            val = scan["v214"].get(key)
            if val:
                return val, url
        return None, None

    # C4.6: parts and labour years may be on different pages; the first
    # page that states each is cited.
    wy = {"warranty_mentioned": False, "parts_years": None, "parts_text": None,
          "labour_years": None, "labour_text": None, "url": None}
    for url, scan in page_scans:
        y = scan["warranty_years"]
        wy["warranty_mentioned"] = wy["warranty_mentioned"] or y["warranty_mentioned"]
        for part in ("parts", "labour"):
            if wy[part + "_years"] is None and y[part + "_years"]:
                wy[part + "_years"] = y[part + "_years"]
                wy[part + "_text"] = y[part + "_text"]
                wy["url"] = wy["url"] or url
    # S13 lines: repair warranty, registration, transfer, claim.
    s13_lines = {k: False for k in ("repair_warranty", "registration",
                                    "transferable", "claim_line")}
    for _url, scan in page_scans:
        if scan["v214"].get("repair_warranty"):
            s13_lines["repair_warranty"] = True
        for line in ("registration", "transferable", "claim_line"):
            if scan["warranty_lines"].get(line):
                s13_lines[line] = True
    # S11 / S12 for the firm's trade (lists approved by Tim 2026-11-28).
    s11_covers = {k: None for k, _p in S11_LINE_PATTERNS.get(trade, ())}
    s12_answers = []
    for _url, scan in page_scans:
        by_trade = scan["v214"].get("estimate_lines_by_trade") or {}
        for k, v in (by_trade.get(trade) or {}).items():
            if v and not s11_covers.get(k):
                s11_covers[k] = v
        for a in (scan["v214"].get("sales_visit_by_trade") or {}).get(trade) or []:
            if a not in s12_answers:
                s12_answers.append(a)

    # Phones and names across sources.
    website_phones = []
    # Spec v2.27 s.6.6: every page read counts (home, service, contact, the
    # C2 and warranty pages), and tel: links in the HTML.
    for src in (home_scan, svc_scan, contact_scan, c2_scan, w_scan):
        website_phones.extend(src["phones"])
    if site_pages:
        for key in ("home_html", "service_html", "c2_html"):
            website_phones.extend(tel_link_phones(pages.get(key) or ""))
    if site_pages and pages.get("home_json_ld", {}).get("node", {}).get("telephone"):
        website_phones.append(
            str(pages["home_json_ld"]["node"]["telephone"]))
    all_phones = list(website_phones)
    if listing and listing["phone"]:
        all_phones.append(listing["phone"])
    if yelp.get("accessible") and yelp.get("phone"):
        all_phones.append(yelp["phone"])
    site_name = pages["site_name"] if site_pages else None
    listing_name = listing["name"] if listing else None

    # --- Google listing (Places API, Spec v2.14 s.4, s.13) ---------------
    # The read made by the closed-status check is reused; a text search
    # held in memory is re-classified with the phones read from the
    # website. gf (Google's figures and wording) is used in memory to
    # decide results and is never written: rows, notes and files carry
    # only the place ID, the per-Item result, the Maps link and checked_at.
    # Place record (Spec v2.24 s.13), made once here: it gives the street address for the Google
    # name-and-address search (Spec v2.25 s.13) and the evidence for C2.5 to C2.8 (s.6.11).
    prec = places_record(firm, pages if (pages and use_site) else None)
    if pages is not None:
        pages["_places_record"] = prec
    street = prec.get("address_street") or (firm.get("address") or "").split(",")[0] or None
    google = google_read_for(
        firm, phones=website_phones if use_site else [],
        websites=[website_url, pages["home_url"] if pages else None]
        if use_site else [website_url], street=street)
    gf = google.facts if google.found else {}
    gy["google_read"] = google
    if google.found:
        notes.append("Google: Places API read — place ID %s (%s), %s, "
                     "checked_at %s. Per-Item results are in the rows; "
                     "Google's wording and figures are not stored (Spec "
                     "v2.14 s.4)." % (google.place_id, google.place_id_source,
                                      google.maps_url, google.checked_at))
    else:
        notes.append("Google: %s — %s. Google is Not accessible (Not "
                     "confirmed) for G1, G6.1, C1.1, C1.2, C1.4, C5.1, C5.2 "
                     "and C6.1 unless another source decides them."
                     % ("no listing found" if google.status == "absent"
                        else "not confirmed", google.reason))
    if google.review_queue:
        notes.append("Google place ID to the review queue (Spec s.13): %s; "
                     "candidate place IDs: %s"
                     % (google.review_queue["reason"],
                        ", ".join(google.review_queue["candidate_place_ids"]) or "none"))

    # Licence (website first, then the listing description).
    website_licence = svc_scan["licence"] or home_scan["licence"]
    licence_no = website_licence or listing_scan["licence"]
    if website_licence:
        notes.append("Licence published on the website: %s" % website_licence)
    elif licence_no:
        notes.append("Licence published on the Meta listing: %s" % licence_no)

    # Hours: website day-by-day wins; otherwise the listing's partial hours.
    hours_day_by_day = home_scan["hours_day_by_day"] or \
        svc_scan["hours_day_by_day"]
    hours_text = svc_scan["hours_text"] or home_scan["hours_text"]
    listing_days = {h.get("day_of_week") for h in (listing["opening_hours"] if listing else [])}
    hours_partial = home_scan["hours_partial"] or svc_scan["hours_partial"] or bool(listing_days)
    if not hours_text and listing_days:
        hours_text = "Listing hours (partial): %s" % ", ".join(sorted(listing_days))
    emergency = svc_scan["emergency"] or home_scan["emergency"] or \
        listing_scan["emergency"]
    # Google listing hours (Places API): day-by-day when the listing has a
    # weekly schedule. The website's own hours text wins for the evidence
    # wording; Google's hours are never written (Spec s.4).
    google_hours = (gf.get("hours") or {}) if gf else {}
    if not hours_day_by_day and google_hours.get("day_by_day"):
        hours_day_by_day = True
        hours_text = ("day-by-day hours on the Google listing, place %s (%s, "
                      "checked_at %s; %s)" % (google.place_id, google.maps_url,
                                              google.checked_at, GOOGLE_NOT_STORED))

    # Founding years per source (llms.txt is the firm's own site).
    founding_years = {}
    for src_name, scan in (("website", home_scan), ("website", svc_scan),
                           ("meta", listing_scan)):
        if scan["founding_year"] is not None:
            founding_years.setdefault(src_name, scan["founding_year"])
    if site_pages and pages.get("llms", {}).get("body"):
        llms_scan = scan_text(pages["llms"]["body"])
        if llms_scan["founding_year"] is not None:
            founding_years.setdefault("website", llms_scan["founding_year"])
            notes.append("Founding year from the firm's llms.txt: %d"
                         % llms_scan["founding_year"])

    # Service-area page evidence (C2). C2.1 is town+ZIP only (Spec s.6.2).
    c2_page = {
        "accessible": site_pages,
        "reason": "" if site_pages else "no readable website",
        "names_town_zip": bool(c2_scan["names_town_zip"]),
        "install_repair_separate": bool(c2_scan["has_install"] and c2_scan["has_repair"]),
        "brands_listed": bool(c2_scan["brands"] and c2_scan["system_types"]),
        "phone_and_booking": bool(c2_scan["phones"] and
                                  (c2_scan["booking_text"] or c2_scan["phones"])),
    }
    if c2_scan["brands"] or c2_scan["system_types"]:
        notes.append("Service-area page brands: %s; system types: %s"
                     % (", ".join(c2_scan["brands"]) or "none",
                        ", ".join(c2_scan["system_types"]) or "none"))

    # G1: names across the sources actually read.
    names = {}
    if site_name:
        names["website"] = site_name
    if listing_name:
        names["meta"] = listing_name
    if yelp.get("accessible") and yelp.get("name"):
        names["yelp"] = yelp["name"]
    if gf.get("name"):
        names["google"] = gf["name"]   # engine writes only matches / differs
    # Closed flag. A closed firm is not audited (Spec v2.13 s.5): run_all
    # skips it before this point (closure_check). Kept for the record.
    closed_flag = None
    if listing:
        if listing["is_permanently_closed"]:
            closed_flag = "permanently closed (Meta listing)"
        elif listing["is_temporarily_closed"]:
            closed_flag = "temporarily closed (Meta listing)"
    if not closed_flag and google.business_status in ("permanently closed",
                                                      "temporarily closed"):
        closed_flag = "%s (Google business status, place %s)" % (
            google.business_status, google.place_id)

    # --- Listing Items G6.1 / G6.2 / G6.3 (Spec v2.14 s.6.3) -------------
    # Each platform is matched on its own: name (G1 normalisation) against
    # the website's name (the recorded firm name when there is no readable
    # website), phone against the website's phones (the recorded phone when
    # there is no readable website), and a Primary Business Category that
    # fits the trade. No listing source the harness reads shows a service
    # area, so the service-area criterion is not tested (it counts only
    # where the platform shows one; Google never does).
    ref_name = site_name or (None if use_site else firm["name"])
    ref_phones = {norm_phone(p) for p in website_phones} - {None}
    if not ref_phones and not use_site and firm.get("phone_recorded"):
        ref_phones = {norm_phone(firm["phone_recorded"])} - {None}

    def _listing_match(cand_name, cand_phone, cand_cats, redact=False, alt_name=None):
        """redact=True (Google): the mismatch text names the field that
        differs, never the listing's value (Spec s.4). alt_name (G6.1, Spec
        v2.21): the firm's name on the firm list also counts as a match, so a
        website title that is not the firm's name does not fail the listing."""
        name_ok = (norm_text(cand_name) == norm_text(ref_name)
                   if cand_name and ref_name else None)
        # Spec v2.27 s.4.3 rule 2b: a readable website that shows no name or no
        # phone fails the match firm side (WEBSITE-NO-NAME / WEBSITE-NO-PHONE).
        no_name = bool(use_site and site_pages and not ref_name and cand_name)
        no_phone = bool(use_site and site_pages and not ref_phones and cand_phone)
        if no_name:
            name_ok = False
        if cand_name and alt_name and name_ok is not True and not no_name and \
                norm_text(cand_name) == norm_text(alt_name):
            name_ok = True
        if not cand_phone:
            phone_ok = False
        elif ref_phones:
            phone_ok = norm_phone(cand_phone) in ref_phones
        elif no_phone:
            phone_ok = False
        else:
            phone_ok = None
        cat_ok = category_fits_trade(cand_cats, trade)
        mismatch = []
        if no_name:
            mismatch.append("the website shows no business name to match the listing against")
        elif name_ok is False:
            mismatch.append("listing name differs from %r" % ref_name if redact else
                            "listing name %r does not match %r" % (cand_name, ref_name))
        if no_phone:
            mismatch.append("the website shows no phone number to match the listing against")
        elif phone_ok is False:
            mismatch.append(("listing phone %s the unique primary phone (%s)"
                             % ("is not published" if not cand_phone else "is not",
                                ", ".join(sorted(ref_phones)) or "none"))
                            if redact else
                            "listing phone %s is not the unique primary phone (%s)"
                            % (cand_phone or "not published",
                               ", ".join(sorted(ref_phones)) or "none"))
        if cat_ok is False:
            mismatch.append("listing Primary Business Category does not fit %s" % trade
                            if redact else
                            "listing categories (%s) do not fit %s"
                            % (", ".join(cand_cats or []), trade))
        return {"name_match": name_ok, "phone_match": phone_ok,
                "category_match": cat_ok, "mismatch": "; ".join(mismatch),
                "website_no_name": no_name, "website_no_phone": no_phone}

    # G6.1 Google: the Places API read (place ID confirmed by phone or
    # website, Spec s.13). No service area is tested for Google (s.6.3).
    if google.found:
        g61 = {"status": "found",
               "listing": {"place_id": google.place_id, "url": google.maps_url,
                           "checked_at": google.checked_at}}
        g61.update(_listing_match(gf.get("name"), gf.get("phone"),
                                  gf.get("categories"), redact=True,
                                  alt_name=firm.get("name")))
        # Spec v2.21 s.6.3: a phone-only difference is a warning when the
        # listing's website is the firm's website (registrable domain).
        own_site = (pages.get("home_url") if site_pages else None) or firm.get("website")
        g_dom = GP.site_domain(GP.norm_website(gf.get("website")))
        g61["website_match"] = bool(g_dom and own_site and
                                    g_dom == GP.site_domain(GP.norm_website(own_site)))
        # Spec v2.27 s.13: found by name and address with another phone and
        # website (firm side, GOOGLE-PHONE-DIFFERS); duplicate listings.
        g61["phone_differs"] = bool(getattr(google, "phone_differs", False))
        g61["duplicates"] = [GP.maps_url(i) for i in (getattr(google, "others", None) or [])]
        if g61["phone_differs"]:
            g61["website_match"] = False
    elif google.status == "absent":
        g61 = {"status": "absent", "search": google.search, "reason": google.reason}
    else:
        g61 = {"status": "not_checked", "reason": google.reason,
               "search": google.search}
    # G6.2 Meta: the Meta place by place ID (Places CLI). With no place ID
    # the area's Meta place feed is not known to have been checked, unless
    # the firm or discovery record says it was (then absence is a Fail).
    if listing:
        g62 = {"status": "found",
               "listing": {"name": listing_name, "phone": listing["phone"],
                           "place_id": listing["place_id"],
                           "categories": listing["categories"]}}
        g62.update(_listing_match(listing_name, listing["phone"],
                                  listing["categories"]))
    elif place_id:
        g62 = {"status": "not_checked",
               "reason": "Meta place %s could not be read%s" % (
                   place_id, " (not returned by the latest Meta place sweep, "
                   "%s)" % firm["meta_feed_sweep"]
                   if firm.get("meta_feed_sweep") else "")}
    elif disc.get("meta_feed_checked") or firm.get("meta_feed_checked"):
        checked = disc.get("meta_feed_checked") or firm.get("meta_feed_checked")
        g62 = {"status": "absent",
               "search": checked if str(checked).startswith("Muse Meta place lookup")
               else "Meta place feed for the area (%s)" % checked}
    else:
        g62 = {"status": "not_checked",
               "reason": "no Meta place ID, and the Meta place feed for the "
               "area has not been checked for this firm"}
    # S17 Facebook pages (Spec v2.21 s.9): the Meta place's page and the
    # Facebook page links on the website pages read; pages are listed, not read.
    site_fb = []
    if site_pages:
        for key in ("home_html", "service_html", "c2_html"):
            for u in facebook_links(pages.get(key)):
                if u.lower() not in {x.lower() for x in site_fb}:
                    site_fb.append(u)
    web_phone_list = []
    for p in website_phones:
        if norm_phone(p) and norm_phone(p) not in {norm_phone(x) for x in web_phone_list}:
            web_phone_list.append(p)
    fb_ev = {"meta_checked": bool(listing) or g62.get("status") == "absent",
             "meta_found": bool(listing),
             "meta_place_id": listing["place_id"] if listing else None,
             "meta_page_url": firm.get("facebook_page_url") or "",
             "page_source": "Meta place" if listing else "firm list",
             "meta_phone": listing["phone"] if listing else None,
             "meta_phone_match": g62.get("phone_match") if listing else None,
             "website_phones": web_phone_list,
             "site_links": site_fb,
             "no_site": not site_pages}
    # G6.3 Yelp: web search (google_yelp.fetch_yelp platform_status).
    if yelp.get("accessible"):
        g63 = {"status": "found",
               "listing": {"name": yelp.get("name"), "phone": yelp.get("phone"),
                           "url": yelp.get("url"),
                           "categories": yelp.get("categories")}}
        g63.update(_listing_match(yelp.get("name"), yelp.get("phone"),
                                  yelp.get("categories")))
        # Spec v2.26: found by name and address with another phone (firm side,
        # YELP-PHONE-DIFFERS); duplicate listings settled by most reviews.
        g63["phone_differs"] = bool(yelp.get("phone_differs"))
        g63["duplicates"] = list(yelp.get("duplicates") or [])
    else:
        g63 = {"status": yelp.get("platform_status") or "not_checked",
               "reason": yelp.get("reason", ""),
               "search": yelp.get("search") or "web search for name and town"}

    def _identity_match(g):
        if g.get("status") != "found":
            return None
        if g.get("name_match") is False or g.get("phone_match") is False:
            return False
        if g.get("name_match") and g.get("phone_match"):
            return True
        return None

    # Rating platforms (C1.1, C1.2, C1.4): Meta, Yelp and Google (Places
    # API). Google's rating and count are used here, in memory, and the
    # engine writes only the result for them ("redacted", Spec s.4). The
    # Places API omits rating and userRatingCount for a listing with no
    # reviews, so a found listing with no count is read as 0 reviews.
    rating_platforms = {}
    if listing:
        rating_platforms["meta"] = {
            "rating": listing["rating"], "count": listing["rating_count"],
            "accessible": True, "identity_match": _identity_match(g62),
            "url": "Meta place %s" % listing["place_id"]}
    if yelp.get("accessible"):
        rating_platforms["yelp"] = {
            "rating": yelp["rating"], "count": yelp["count"],
            "accessible": True, "identity_match": _identity_match(g63),
            "url": yelp.get("url"), "redacted": bool(yelp.get("yelp_api"))}
    if google.found:
        rating_platforms["google"] = {
            "rating": gf.get("rating"), "count": gf.get("count") or 0,
            "accessible": True, "identity_match": _identity_match(g61),
            "url": google.maps_url, "redacted": True}
    else:
        rating_platforms["google"] = {
            "rating": None, "count": None, "accessible": False}
    if google.found:
        # Which fields matched or differed — the storable per-Item result
        # (Spec s.4); never the values themselves.
        def _mw(ok):
            return {True: "matched", False: "differs", None: "not compared"}[ok]
        g_site = GP.norm_website(gf.get("website"))
        ref_sites = {GP.norm_website(u) for u in
                     (website_url, pages["home_url"] if pages else None)} - {None}
        gcount = gf.get("count") or 0
        google.field_results = {
            "name": _mw(g61.get("name_match")),
            "phone": _mw(g61.get("phone_match")),
            "primary_business_category": {True: "fits the trade", False: "does not fit the trade",
                                          None: "not shown"}[g61.get("category_match")],
            "website": ("not shown" if not g_site else
                        _mw(g_site in ref_sites) if ref_sites else "not compared"),
            "rating": "read" if gf.get("rating") is not None else "not shown",
            "review_count": ("none" if not gcount else
                             "%d or more" % 100 if gcount >= 100 else "fewer than 100"),
            "hours": "day-by-day read" if google_hours.get("day_by_day") else "not shown",
            "business_status": google.business_status or "not shown",
        }
    own_site_rating = svc_scan["rating"] if svc_scan["rating"] is not None \
        else home_scan["rating"]
    own_site_count = svc_scan["rating_count"] if svc_scan["rating_count"] is not None \
        else home_scan["rating_count"]
    website_rating = None
    if own_site_rating is not None:
        website_rating = {"rating": own_site_rating, "count": own_site_count}

    # --- Identity not confirmed (Spec v2.14 s.6.6) -----------------------
    listing_names = {}
    if listing_name:
        listing_names["meta"] = listing_name
    if yelp.get("accessible") and yelp.get("name"):
        listing_names["yelp"] = yelp["name"]
    if gf.get("name"):
        listing_names["google"] = gf["name"]   # never written (engine redacts)
    site_text = " ".join(filter(None, [pages.get("home_text") if site_pages else "",
                                       pages.get("service_text") if site_pages else "",
                                       pages.get("contact_text") if site_pages else ""]))
    listing_phones = {norm_phone(p) for p in
                      ([listing["phone"]] if listing else []) +
                      ([yelp.get("phone")] if yelp.get("accessible") else []) +
                      ([gf.get("phone")] if gf.get("phone") else [])} - {None}
    # Spec v2.32 change 4: the phones each source shows, kept in firm_phones by the loader (load_phones.py).
    # Only phone numbers are kept from Google (no ratings, reviews or wording; Spec s.4).
    firm["_phones_record"] = {
        "firm_id": firm.get("firm_id"),
        "website_readable": bool(use_site),
        "website": sorted({norm_phone(p) for p in website_phones} - {None}) if use_site else [],
        "google": norm_phone(gf.get("phone")) if gf.get("phone") else None,
        "meta": norm_phone(listing["phone"]) if listing and listing.get("phone") else None,
        "yelp": norm_phone(yelp.get("phone")) if yelp.get("accessible") and yelp.get("phone") else None,
        "checked_on": run_date,
    }
    listing_addresses = []
    if listing and listing.get("address"):
        a = listing["address"]
        listing_addresses.append(a.get("street") or a.get("street_address")
                                 or a.get("line1") or "" if isinstance(a, dict) else str(a))
    if yelp.get("accessible") and yelp.get("address"):
        listing_addresses.append(yelp["address"])
    if gf.get("address"):
        listing_addresses.append(gf["address"])
    identity_ev = {
        "website_name": site_name,
        "listing_names": listing_names,
        "ties": {
            "phone": bool(ref_phones & listing_phones) if use_site else False,
            "address": any(_street_in_text(a, site_text) for a in listing_addresses),
            "licence": bool(website_licence and listing_scan["licence"] and
                            norm_licence(website_licence) == norm_licence(listing_scan["licence"])),
        },
    }

    # --- BBB, licence, M2, M4 -------------------------------------------
    bbb = _bbb_evidence(firm["name"], notes)
    licence_ev = {"published": bool(licence_no),
                  "source": "website" if website_licence else
                  ("meta listing" if licence_no else None)}
    if licence_no:
        licence_ev["number"] = licence_no
        lic_type = "Electrical Contractor" if licence_no.startswith("TECL") \
            else "A/C Contractor"
        reg = F.tdlr_lookup(licence_no, lic_type, run_date)
        prev = firm.get("licence_reading") or {}
        if not reg.get("accessible", True) and prev.get("number") and \
                norm_licence(prev["number"]) == norm_licence(licence_no):
            # Spec v2.33 amendment (Tim 2026-12-20): the register is unavailable, so the
            # last real reading of the same licence (within 45 days, Spec v2.36) is used instead.
            reg = {"accessible": True, "active": bool(prev.get("active")),
                   "previous_reading": prev.get("date"), "reason": reg.get("reason", ""),
                   "note": "previous reading of %s; register unavailable: %s"
                   % (prev.get("date"), reg.get("reason", ""))}
        licence_ev["register"] = reg
        notes.append("TDLR %s %s: accessible=%s active=%s (%s)"
                     % (lic_type, licence_no, reg.get("accessible"),
                        reg.get("active"), reg.get("note") or reg.get("reason", "")))
        F.polite_sleep()

    home_ld = pages["home_json_ld"] if site_pages else {"accessible": False, "reason": "no readable website"}
    svc_ld = pages["service_json_ld"] if site_pages else None
    if svc_ld is None:
        m4 = {"accessible": home_ld.get("accessible", True),
              "present": bool(home_ld.get("present")),
              "mismatch": home_ld.get("mismatch"),
              "reason": home_ld.get("reason", "")}
        m4_pages = "homepage only (no separate service page)"
    else:
        m4 = {"accessible": bool(home_ld.get("accessible", True) and svc_ld.get("accessible", True)),
              "present": bool(home_ld.get("present") and svc_ld.get("present")),
              "mismatch": home_ld.get("mismatch") or svc_ld.get("mismatch"),
              "reason": ""}
        m4_pages = "homepage + service page"
    if site_pages:
        notes.append("M4 JSON-LD checked on %s: homepage present=%s, service page present=%s"
                     % (m4_pages, home_ld.get("present"),
                        svc_ld.get("present") if svc_ld is not None else "n/a"))

    m2_missing = set()
    m2_accessible = True
    m2_reason = ""
    for label, m2 in (("homepage", pages["home_m2"] if site_pages else None),
                      ("service page", pages["service_m2"] if site_pages else None)):
        if m2 is None:
            continue
        if not m2.get("accessible", True):
            m2_accessible = False
            m2_reason = "%s: %s" % (label, m2.get("reason", ""))
        else:
            m2_missing.update(m2.get("missing_facts") or [])

    insurance, insurance_url = _statement("insurance")
    financing, financing_url = _statement("financing")
    epa, epa_url = _statement("epa_608")
    rebates, rebates_url = _statement("rebates")
    ror, ror_url = _statement("repair_or_replace")
    no_site = "" if site_pages else "no readable website"
    area_ev = area_evidence(pages if site_pages else None, no_site)

    items = {
        "C1.1": {"rating_platforms": rating_platforms,
                 "own_site_rating": ("%s on %s" % (own_site_rating, own_site_count)
                                     if own_site_rating is not None else None)},
        "C1.2": {"website_rating": website_rating,
                 "rating_platforms": rating_platforms},
        "C1.4": {"review_platforms": rating_platforms},
        "C2.1": dict(area_ev["c21"], town=TOWN, zip=ZIP, service_area_page=c2_page),
        "C2.2": {"service_area_page": c2_page},
        "C2.3": {"service_area_page": c2_page},
        "C2.4": {"service_area_page": c2_page},
        "C3.1": {"licence": licence_ev, "trade": trade},
        "G6.1": g61,
        "G6.2": g62,
        "G6.3": g63,
        "C3.2": {"bbb": bbb},
        "C3.3": {"accessible": site_pages, "reason": no_site,
                 "statement": insurance, "url": insurance_url,
                 "pages_read": pages_read},
        "C4.2": {"diagnostic_fee": {"accessible": site_pages,
                                    "amount": price_scan["diagnostic_amount"],
                                    "mentioned": bool(price_scan["diagnostic_mentioned"]),
                                    "text": price_scan["diagnostic_text"] or ""}},
        "C4.3": {"free_estimate_install": {"accessible": site_pages,
                                           "stated": bool(price_scan["free_estimate_install"]),
                                           "text": price_scan["free_estimate_text"] or ""}},
        "C4.4": {"free_estimate_repair": {"accessible": site_pages,
                                          "stated": bool(price_scan["free_estimate_repair"]),
                                          "text": price_scan["free_estimate_text"] or ""}},
        "C4.5": {"accessible": site_pages, "reason": no_site,
                 "statement": financing, "url": financing_url,
                 "pages_read": pages_read},
        "C4.6": dict(wy, accessible=site_pages, reason=no_site,
                     pages_read=pages_read),
        "C5.1": {"hours": {"accessible": bool(site_pages or listing or google.found),
                           "day_by_day": hours_day_by_day,
                           "partial": hours_partial and not hours_day_by_day,
                           "text": hours_text or "",
                           "emergency_claim_verified": bool(emergency),
                           "emergency_claim": emergency or ""}},
        "C5.2": {"hours_consistency": {"accessible": bool(site_pages or listing or google.found),
                                       "verified_24h_claim": emergency if hours_day_by_day else None}},
        "C6.1": {"phones": all_phones,
                 # Google's phone decides the result; the engine never writes it.
                 "redacted_phones": {"google": gf["phone"]} if gf.get("phone") else {}},
        "C6.2": {"founding_years": founding_years},
        "G1": {"names": names},
        "C7.1": {"robots_txt": pages["robots"] if site_pages else
                 {"accessible": False, "reason": "no readable website"}},
        "C7.2": {"initial_html": {"accessible": m2_accessible and site_pages,
                                  "missing_facts": sorted(m2_missing),
                                  "reason": m2_reason or no_site}},
        "C7.3": {"json_ld": m4},
        "C7.4": {"sitemap": pages["sitemap"] if site_pages else
                 {"accessible": False, "reason": "no readable website"}},
    }

    # Ranking Suggestions S1-S13 (hard Observed rules, Spec s.4.3 rule 8,
    # s.9). The evidence key stays "levers" (internal only).
    levers = {
        "booking_route": {
            "accessible": site_pages,
            "route": price_scan["booking_text"] or "",
            "next_step": price_scan["next_step"] or "",
            "written_quote": price_scan["written_quote"] or ""},
        "availability": {
            "accessible": site_pages,
            "next_appointment": price_scan["next_appointment"] or "",
            "emergency_window": emergency or ""},
        "price": {
            "accessible": site_pages,
            "diagnostic_fee": price_scan["diagnostic_amount"],
            "price_range": None,
            "written_quote_process": price_scan["written_quote"] or ""},
        "brand_coverage": {
            "accessible": site_pages,
            "brands_listed": ", ".join(c2_scan["brands"]) if c2_scan["brands"] else ""},
        "dispatch": {"accessible": site_pages},
        "llms_txt": pages["llms"] if site_pages else
        {"accessible": False, "reason": "no readable website"},
        "epa_608": {"accessible": site_pages, "trade": trade,
                    "statement": epa, "url": epa_url, "reason": no_site},
        "rebates": {"accessible": site_pages, "statement": rebates,
                    "url": rebates_url, "reason": no_site},
        # S9: Bing Places and Apple Maps cannot be checked automatically yet.
        "bing_apple_maps": {},
        "repair_or_replace": {"accessible": site_pages, "statement": ror,
                              "url": ror_url, "reason": no_site},
        "install_estimate_contents": {"accessible": site_pages, "trade": trade,
                                      "covers": s11_covers, "reason": no_site},
        "sales_visit_answers": {"accessible": site_pages, "trade": trade,
                                "answers": s12_answers, "reason": no_site},
        "warranty_details": {"accessible": site_pages, "lines": s13_lines,
                             "reason": no_site},
        "location_page": area_ev["s14"],
        "area_structured_data": area_ev["s15"],
        # S16: no listing source the audit reads shows a service area yet.
        "listing_service_area": {},
        # S17 Facebook pages (Spec v2.21 s.9, Tim 2026-12-12).
        "facebook_pages": fb_ev,
        # S18 (Spec v2.29; C1.2 until v2.28): the rating figures, as advice.
        "rating_consistency": {"website_rating": website_rating,
                               "rating_platforms": rating_platforms},
    }

    # v2.25 Items (Spec s.6.11): searched town, nearby places, nearby ZIP and firm location from the
    # place record (Spec v2.24 s.13) and the firm list; 24-hour service; readable website.
    from aisharc_harness.rules.area_items import area_item_evidence
    if not site_pages:
        prec = places_record(firm, None)
    items.update(area_item_evidence(prec, firm.get("town") or TOWN, firm.get("town_zip") or ZIP,
                                    firm.get("firm_zip")))
    h247 = bool(emergency and re.search(r"24/7|24[- ]hours?", emergency, re.I))
    items["C5.3"] = {"h247": h247, "text": emergency if h247 else ""}
    items["C7.5"] = {"readable": bool(site_pages)}
    # Strong listing (Spec v2.25 s.5): Google's and Yelp's rating and review count, in memory only; the
    # engine stores the yes/no and the platform, never the figures.
    strong_listing = {
        "google": {"rating": gf.get("rating"), "reviews": gf.get("count")} if gf else {},
        "yelp": ({"rating": yelp.get("rating"), "reviews": yelp.get("count")}
                 if yelp.get("accessible") else {}),
    }

    website_ev["closed_flag"] = closed_flag
    evidence = {"website": website_ev, "items": items, "levers": levers,
                "identity": identity_ev, "strong_listing": strong_listing}

    # Source URL per row (for audit-data.json).
    meta_ref = "Meta place %s" % place_id if place_id else "no Meta listing"
    yelp_ref = "Yelp %s" % yelp["url"] if yelp.get("accessible") else "Yelp not readable"
    google_ref = google.ref()
    home_url = pages["home_url"] if site_pages else ""
    svc_url = pages["service_url"] if site_pages else ""
    c2_url = pages["c2_url"] if site_pages else ""
    pages_ref = "; ".join(pages_read)
    source_map = {
        "C1.1": "%s; %s; %s" % (meta_ref, yelp_ref, google_ref),
        "C1.2": "%s; %s; %s; %s" % (home_url or "no readable website", meta_ref,
                                    yelp_ref, google_ref),
        "C1.4": "%s; %s; %s" % (meta_ref, yelp_ref, google_ref),
        "C2.1": area_ev["c21"].get("found_url") or c2_url,
        "C2.2": c2_url, "C2.3": c2_url, "C2.4": c2_url,
        "C3.1": "%s; TDLR data.texas.gov (dataset 7358-krk7)"
                % (home_url or meta_ref),
        "G6.1": google_ref,
        "G6.2": meta_ref,
        "G6.3": yelp.get("url") if yelp.get("accessible") else
                (yelp.get("search") or "Yelp web search"),
        "C3.2": bbb["profile_url"] or bbb["search_url"],
        "C3.3": insurance_url or pages_ref,
        "C4.2": c2_url or home_url,
        "C4.3": c2_url or home_url,
        "C4.4": c2_url or home_url,
        "C4.5": financing_url or pages_ref,
        "C4.6": wy["url"] or pages_ref,
        "C5.1": "%s; %s; %s" % (home_url or "no readable website", meta_ref, google_ref),
        "C5.2": "%s; %s; %s" % (home_url or "no readable website", meta_ref, google_ref),
        "C6.1": "%s; %s; %s; %s" % (home_url or "no readable website", meta_ref,
                                    yelp_ref, google_ref),
        "C6.2": "%s; %s" % (home_url, meta_ref),
        "G1": "%s; %s; %s; %s" % (home_url or "no readable website", meta_ref,
                                  yelp_ref, google_ref),
        "C7.1": pages["robots"]["url"] if site_pages else "",
        "C7.2": home_url,
        "C7.3": "%s; %s" % (home_url, svc_url or "no separate service page") if site_pages else "",
        "C7.4": pages["sitemap"].get("checked_url", "") if site_pages else "",
        "C2.5": prec.get("sa_source_url") or pages_ref,
        "C2.6": prec.get("sa_source_url") or pages_ref,
        "C2.7": prec.get("sa_source_url") or pages_ref,
        "C2.8": "firm list" if firm.get("firm_zip") else (prec.get("address_url") or "firm list"),
        "C5.3": "%s; %s; %s" % (home_url or "no readable website", meta_ref, google_ref),
        "C7.5": home_url or "no readable website",
        "booking_route": home_url,
        "availability": home_url,
        "price": home_url,
        "brand_coverage": c2_url,
        "dispatch": c2_url,
        "llms_txt": pages["llms"]["url"] if site_pages else "",
        "epa_608": epa_url or pages_ref,
        "rebates": rebates_url or pages_ref,
        "bing_apple_maps": "",
        "repair_or_replace": ror_url or pages_ref,
        "install_estimate_contents": pages_ref,
        "sales_visit_answers": pages_ref,
        "warranty_details": pages_ref,
        "location_page": area_ev["s14"].get("url") or "; ".join(area_ev["c21"].get("pages_read", [])),
        "area_structured_data": area_ev["s15"].get("source", ""),
        "listing_service_area": "",
        "facebook_pages": "; ".join(([firm["facebook_page_url"]] if firm.get("facebook_page_url") else [])
                                    + [u for u in site_fb if u != firm.get("facebook_page_url")]) or meta_ref,
        "rating_consistency": "%s; %s; %s; %s" % (home_url or "no readable website", meta_ref,
                                                  yelp_ref, google_ref),
    }
    return evidence, source_map, notes, pages, listing, gy


TRADE_NAMES = {"hvac": "HVAC", "plumbing": "Plumbing",
               "electrical": "Electrical", "roofing": "Roofing"}
_TRADE_CATEGORY_WORDS = {
    # Spec v2.21 s.6.3 (Tim, 2026-12-12): a firm on the HVAC list whose listing
    # leads with plumbing or electrical (multi-trade firms) fits HVAC.
    "HVAC": ("heating", "air conditioning", "hvac", "cooling", "furnace",
             "refrigeration", "plumb", "electric"),
    "Plumbing": ("plumb", "water heater", "drain", "sewer"),
    "Electrical": ("electric",),
    "Roofing": ("roof",),
}
_GENERIC_CATEGORY_WORDS = ("contractor", "local service", "home improvement",
                           "home services", "handyman")


def category_fits_trade(categories, trade: str):
    """True when a listing's categories fit the trade (Spec s.6.3): a
    trade category, or a generic trade category (Contractor, Local Service,
    Home Improvement — Meta has no 'HVAC Contractor' label and many firms
    list as plain 'Contractor'); False when every category is a specific
    other trade; None when the listing shows no category."""
    cats = [c for c in (categories or []) if c]
    if not cats:
        return None
    low = " ".join(cats).lower()
    if any(w in low for w in _TRADE_CATEGORY_WORDS.get(trade, ())):
        return True
    if any(w in low for w in _GENERIC_CATEGORY_WORDS):
        return True
    return False


def _street_in_text(address: str, text: str) -> bool:
    """True when a listing's street address (street number and the first
    word of the street name) appears in the website text — the address
    tie for identity (Spec s.6.6)."""
    m = re.match(r"\s*(\d{1,6})\s+(?:[NSEW]\.?\s+)?([A-Za-z0-9]+)", address or "")
    if not m or not text:
        return False
    return bool(re.search(r"\b%s\s+(?:[NSEW]\.?\s+)?%s\b"
                          % (re.escape(m.group(1)), re.escape(m.group(2))),
                          text, re.I))


_PARKED_TEXT = re.compile(
    r"this domain (?:name )?(?:is|may be) for sale|buy this domain|domain (?:is )?parked|"
    r"parked (?:free|domain|by)|is available for purchase|make an offer on this domain|"
    r"related searches|sedo domain parking|hugedomains|dan\.com|afternic", re.I)


_PARKED_LEAD_TEXT = re.compile(
    r"parked domain,? buy it here|this domain is (?:actively )?listed for sale|"
    r"no affiliation with (?:the )?prior owner|inquiries regarding domain purchase|"
    # A registrar's expired-domain page (22 Dec 2026: houstonhvacpros.co showed Namecheap's
    # "Domain registration has expired ... renew it through your Namecheap account"): parked
    # whatever its length (Spec v2.35 amendment, Tim 2026-12-22).
    r"domain registration has expired|this domain (?:name )?(?:has )?expired|"
    r"(?:domain|registration) (?:is )?pending renewal or (?:has )?(?:expired|deletion)|"
    r"renew it through your \w+ account|expired domain parking", re.I)


_PARKING_HOSTS = ("forsale.godaddy.com", "godaddy.com/forsale", "sedo.com", "afternic.com",
                  "dan.com", "hugedomains.com", "parkingcrew.net", "bodis.com",
                  "above.com", "undeveloped.com", "atom.com", "squadhelp.com",
                  "brandbucket.com", "domainmarket.com", "buydomains.com")


def is_parking_host(final_url: str) -> bool:
    """Spec v2.27 s.4.1.1: a home page that redirects to a domain-for-sale or
    parking host is PARKED, whatever the page's length."""
    u = (final_url or "").lower()
    host = urllib.parse.urlsplit(u).netloc
    return any(h in host or (("/" in h) and h in u) for h in _PARKING_HOSTS)


def is_parked_page(text: str, final_url: str) -> bool:
    """A parking / domain-for-sale page: a short page with a parking phrase,
    or a parking path ('/lander') on a short page. A full firm website that
    happens to mention one phrase is not parked. From v2.27 a redirect to a
    domain-for-sale or parking host is parked whatever its length."""
    if is_parking_host(final_url):
        return True
    # A for-sale domain dressed up as a lead page (19 Dec 2026: motherandsonac.com and temperaturecompany.com
    # showed "Parked domain, buy it here", an 877 number and LocalHero links): parked whatever its length.
    if _PARKED_LEAD_TEXT.search(text or ""):
        return True
    path = urllib.parse.urlsplit(final_url or "").path.lower()
    short = len(text or "") < 1500
    if not short:
        return False
    return bool(_PARKED_TEXT.search(text or "")) or path.rstrip("/").endswith("/lander")


def _reg_domain(url: str | None) -> str:
    host = urllib.parse.urlsplit(url or "").netloc.lower().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    parts = host.split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def names_firm_core(firm, text) -> bool:
    """True when the page text names the firm: its full name, or the part before a ' - ' / ' | '
    suffix ("Air Quality Express - Duct Cleaning Houston" -> "Air Quality Express"; Spec v2.35
    amendment of 22 Dec), when that part has at least two words."""
    name = (firm or {}).get("name") or ""
    t = norm_text(text or "")
    if not name or not t:
        return False
    cands = [name] + [name.split(sep, 1)[0] for sep in (" - ", " | ", " – ", " — ") if sep in name]
    return any(norm_text(c) and len(c.split()) >= 2 and norm_text(c) in t for c in cands) or \
        bool(norm_text(name) and norm_text(name) in t)


def left_for_other_site(pages, website_url, firm) -> str:
    """Spec v2.27 s.4.1.1: the home page ended on another site. Returns
    'PARKED' (a domain-for-sale or parking host), 'WRONG-CONTENT' (another
    business, e.g. an expired domain now sending visitors to a shop) or ''
    when the page stayed on the firm's domain or the page it reached still
    names the firm (its name or one of its phones), as after a rebrand."""
    home = (pages or {}).get("home_fetch") or {}
    finals = [getattr(home.get(k), "source_url", "") or "" for k in ("rendered", "initial_html")]
    finals = [f for f in finals if f]
    if not finals or not website_url:
        return ""
    want = _reg_domain(website_url)
    off = [f for f in finals if _reg_domain(f) and _reg_domain(f) != want]
    if not off:
        return ""
    if any(is_parking_host(f) for f in off):
        return "PARKED"
    text = (pages or {}).get("home_text") or ""
    if names_firm_core(firm, text):
        return ""
    phones = {norm_phone(p) for p in [(firm or {}).get("phone_recorded"), (firm or {}).get("phone")]} - {None}
    if phones and any(norm_phone(p) in phones for p in find_phones(text)):
        return ""
    return "WRONG-CONTENT"


_PLACEHOLDER_PAGE_RE = re.compile(
    r"site not found|this site is not published|does not have a domain assigned|"
    r"^\s*index of /|account (?:has been )?suspended|this account has been suspended|"
    r"website (?:is )?coming soon|site is under construction|default web site page|"
    r"welcome to nginx|it works!|future home of", re.I | re.M)
_PRIVACY_ONLY_RE = re.compile(r"^(?:\s*(?:do not sell or share my personal information|"
                              r"privacy policy|cookie|terms)\W*)*$", re.I)


def placeholder_or_empty(pages, firm) -> str:
    """Spec v2.27 s.4.1.1 (amendment 2026-12-16): a home page that is a host's
    placeholder (site not found / not published, a bare directory listing,
    account suspended, coming soon) is SUSPENDED; a home page with almost no
    text (under 150 characters) that names neither the firm nor its phone is
    PARKED when only a privacy or parking line is left, else WRONG-CONTENT
    (the domain does not serve the firm's site). '' otherwise."""
    text = ((pages or {}).get("home_text") or "").strip()
    html = (pages or {}).get("home_html") or ""
    title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    title = F.html_to_text(title.group(1)).strip() if title else ""
    name = (firm or {}).get("name") or ""
    phones = {norm_phone(p) for p in [(firm or {}).get("phone_recorded"), (firm or {}).get("phone")]} - {None}
    names_firm = names_firm_core(firm, text) or \
        bool(phones and any(norm_phone(p) in phones for p in find_phones(text)))
    if names_firm:
        return ""
    if _PLACEHOLDER_PAGE_RE.search(title) or (len(text) < 1500 and _PLACEHOLDER_PAGE_RE.search(text)):
        return "SUSPENDED"
    if len(text) < 150:
        if _PRIVACY_ONLY_RE.match(text) or _PARKED_TEXT.search(text):
            return "PARKED"
        if text:
            return "WRONG-CONTENT"
    return ""


def _website_access_evidence(pages, website_url, firm=None) -> dict:
    """The website-access fields for engine.website_access (Spec s.4.1.1)."""
    if not website_url:
        return {"has_website": False, "unreadable": False, "readable": False,
                "reason": "NO-WEBSITE", "rendered_failed": False,
                "rendered_reason": ""}
    home = (pages or {}).get("home_fetch") or {}

    def code(ev):
        if ev is None or ev.accessible:
            return ""
        m = re.match(r"\[([A-Z-]+)\]", ev.reason or "")
        return m.group(1) if m else ""

    initial = home.get("initial_html")
    rendered = home.get("rendered")
    rendered_failed = bool(rendered is not None and not rendered.accessible
                           and not home.get("rendered_not_attempted"))
    readable = bool((pages or {}).get("home_text"))
    reason = code(initial)
    if not reason:
        # Spec v2.27 s.4.1.1: the home page redirected to another site that
        # does not name the firm (an expired domain, a parking page).
        reason = left_for_other_site(pages, website_url, firm)
    if not reason and is_parked_page((pages or {}).get("home_text") or "",
                                     getattr(initial, "source_url", "") or ""):
        # A parking / domain-for-sale page (Spec s.4.1.1 PARKED, recorded
        # from the page read; auto-detected from 2026-12-09).
        reason = "PARKED"
    if not reason and readable:
        # Spec v2.27 s.4.1.1 (amendment): host placeholders and near-empty pages.
        reason = placeholder_or_empty(pages, firm)
    if (not reason and initial is not None and initial.accessible
            and not readable and rendered_failed):
        # The initial HTML came back with no body text and the rendered
        # read failed too: JS-ONLY, recorded from the page read.
        reason = "JS-ONLY"
    return {"has_website": True,
            "unreadable": bool(home.get("unreadable")),
            "readable": readable,
            "reason": reason,
            "rendered_failed": rendered_failed,
            "rendered_reason": code(rendered)}


# ---------------------------------------------------------------------------
# Outputs (DESIGN.md s.7)
# ---------------------------------------------------------------------------

CATEGORY_NUM = {name: i + 1 for i, name in enumerate(CATEGORY_ORDER)}
FAILED_ITEM_RESULTS = ("Missing", "Conflict", "Not accessible")


def _fix_columns(row, defs: Definitions) -> tuple:
    """(Website change, Listing change, Operational change) for a row.

    Failed Items carry the fix direction (the Field Mapping
    pass_criteria) in the Website change column; this is a first pass —
    the card's Exact Fix text is written by the card build, not by the
    harness. Passed rows and totals carry '—'."""
    blank = ("—", "—", "—")
    if row.row_type == "Item" and row.result in FAILED_ITEM_RESULTS:
        fix = (defs.items.get(row.item_id) or {}).get("pass_criteria", "")
        return (fix or "—", "—", "—")
    return blank


def audit_data_rows(result, firm: dict, source_map: dict,
                    defs: Definitions) -> list:
    """The 48 engine rows in Spec s.13 column order."""
    rows = []
    for row in result.rows:
        if row.row_type == "Item":
            stage = "Stage 2 — AI Shopping Health"
            cat_gate = row.category
            item = "%s %s" % (row.item_id, row.label)
            key = row.item_id
            populates = "Category %d: %s" % (
                CATEGORY_NUM[row.category], row.category)
            counts = "High issue" if row.result in FAILED_ITEM_RESULTS \
                else "Item pass"
            priority = "High issue" if row.result in FAILED_ITEM_RESULTS else "—"
        elif row.row_type == "Category result":
            stage = "Stage 2 — AI Shopping Health"
            cat_gate = row.category
            item = "%s (total)" % row.category
            key = "Category:%s" % row.category
            populates = "Summary — Category %d: points subtotal" % (
                CATEGORY_NUM[row.category])
            counts = "No — category total, not an Item or issue"
            priority = "—"
        else:  # Ranking Suggestion
            # The Section 4 suggestion C3.2 carries Stage "AI Shopping
            # Health" (Sample Audit Data Rev 4); its Item text is the
            # code-plus-description label from the engine. The thirteen
            # Section 6 suggestions (S1-S13) carry the Ranking stage and
            # their label (Spec s.9). C4.1 is withdrawn in v2.14.
            if row.item_id == "C3.2":
                stage = "AI Shopping Health"
            else:
                stage = "Approximate Shopping Health Ranking — ranking suggestions, not scored"
            cat_gate = "Ranking Suggestion"
            item = row.label
            # Section 6 suggestions carry lever_id; C3.2 carries item_id —
            # the source map is keyed by both.
            key = row.lever_id or row.item_id
            populates = "Ranking — suggestion"
            counts = "Ranking Suggestion — not scored"
            priority = "—"
        web, listing, operational = _fix_columns(row, defs)
        rows.append({
            "#": row.seq,
            "Firm": firm["name"],
            "Primary Business Category": PRIMARY_CATEGORY,
            "Query (service)": QUERY,
            "Town + ZIP searched": TOWN_ZIP,
            "Date checked": RUN_DATE,
            "Stage": stage,
            "Row type": row.row_type,
            "Report Card Category / Gate": cat_gate,
            "Item": item,
            "Item result": row.result,
            "Source URL": source_map.get(key, ""),
            "Evidence note": row.evidence,
            "Why it matters": row.why,
            "Website change": web,
            "Listing change": listing,
            "Operational change": operational,
            "Fix priority": priority,
            "Counts toward": counts,
            "Populates": populates,
            # Spec v2.25 s.4.3 rule 2b: whose gap a "Not read" Item is (firm / aisharc), and why.
            "Gap side": row.gap_side,
            "Gap reason": row.gap_reason,
        })
    return rows


def _run_record_primary_email(delivery: dict | None) -> tuple:
    """(primary_email, primary_email_source) for the run record, taken
    from the Delivery Check (Spec s.4.2) — Spec v2.6 s.13.

    The Delivery Check already determines the Primary email per audit;
    the run record reuses its values and never re-derives them. There
    is no Primary email for the run record when the check records
    Multiple/None (s.4.2 rule 4), when there is no delivery check, or
    when a prohibiting do-not-harvest notice bars collection of the
    address (notice_type 'prohibiting': a term prohibiting harvesting
    or unsolicited commercial email) — in those cases both fields are
    None, never an invented address. An address notice (v2.28; called
    can-spam-style before) bars advertising email, not collection, so
    it does not null the address."""
    if not delivery:
        return None, None
    if delivery.get("notice_type") == "prohibiting":
        return None, None
    email = delivery.get("primary_email")
    if not email or email in ("Multiple", "None"):
        return None, None
    return email, delivery.get("primary_email_source") or None


def write_firm_outputs(out_dir: str, firm: dict, disc: dict, result,
                       source_map: dict, notes: list, defs: Definitions,
                       pages, listing, gy: dict | None = None,
                       out_root: str = "", delivery: dict | None = None) -> dict:
    """Per-firm outputs, Spec v2.6 s.13 file naming: all four files share
    the prefix <firm_id>__<query_id>__<vendor>-<product>__<timestamp>
    in runs/<YYYY-MM-DD>/<firm_id>/ — <prefix>__audit-data.json,
    <prefix>__summary.json, <prefix>__human-review.json,
    <prefix>__delivery-check.json."""
    os.makedirs(out_dir, exist_ok=True)
    town = (firm or {}).get("town") or TOWN
    zip_code = (firm or {}).get("town_zip") or ZIP
    query_id = build_query_id(derive_trade(firm), town, zip_code,
                              derive_task_number(firm, QUERY))
    prefix = audit_filename_prefix(firm["firm_id"], query_id, VENDOR,
                                   PRODUCT, FILENAME_TIMESTAMP)
    audit_filename = "%s__audit-data.json" % prefix
    summary_filename = "%s__summary.json" % prefix
    human_review_filename = "%s__human-review.json" % prefix
    delivery_filename = "%s__delivery-check.json" % prefix
    primary_email, primary_email_source = _run_record_primary_email(
        delivery)
    # Google listing (Spec v2.14 s.4): only the place ID, the per-Item
    # result, the Maps link and checked_at are written.
    google = (gy or {}).get("google_read")
    google_items = ("G1", "G6.1", "C1.1", "C1.2", "C1.4", "C5.1", "C5.2", "C6.1")
    if google is not None:
        google.item_results = {r.item_id: r.result for r in result.rows
                               if r.row_type == "Item" and r.item_id in google_items}
        own = set()
        for key in ("website_url", "home_url", "service_url", "c2_url", "contact_url",
                    "warranty_url", "privacy_url", "terms_url"):
            if (pages or {}).get(key):
                own.add(pages[key])
        own.update(ap["url"] for ap in (pages or {}).get("area_pages") or [])
        # The firm's own names (firm list, website) and the Meta place's name
        # are not Google values: an equal Google name inside them is left as
        # it is (Spec v2.21; "listing name differs from '[Google value not
        # stored]'" and a Meta place named "[Google value not stored]").
        own.update(v for v in (firm.get("name"), (pages or {}).get("site_name"),
                               (listing or {}).get("name")) if v)
        for r in list(result.rows) + list(result.human_review):
            r.evidence = GP.sanitise(r.evidence, google, keep=own)
        notes = [GP.sanitise(n, google, keep=own) for n in notes]
    google_stored = google.stored() if google is not None else None
    # Yelp Places API read (Tim, 2026-12-09): Yelp's name, phone and
    # categories are kept out of every written text, as Google's are.
    yapi = (gy or {}).get("yelp") or {}
    if yapi.get("yelp_api") and yapi.get("accessible"):
        own = set((pages or {}).get(k) for k in ("website_url", "home_url") if (pages or {}).get(k))
        # The firm's own name and phone are the firm's data, not Yelp's: a Yelp
        # value inside them is left as it is (2026-12-09: "website: Round
        # Services LLC" was cut to "[Yelp value not stored] LLC").
        own.update(v for v in (firm.get("name"), firm.get("phone_recorded"),
                               (pages or {}).get("site_name"), (listing or {}).get("name")) if v)
        for r in list(result.rows) + list(result.human_review):
            r.evidence = sanitise_yelp(r.evidence, yapi, keep=own)
        notes = [sanitise_yelp(n, yapi, keep=own) for n in notes]
    run_record = {
        "run_id": RUN_ID,
        "firm_id": firm["firm_id"],
        "firm": firm["name"],
        "group_2026": firm.get("group_2026"),
        "query": QUERY,
        "query_id": query_id,
        "town_zip": TOWN_ZIP,
        "checked_at": CHECKED_AT,
        "spec_version": SPEC_VERSION,
        "vendor": VENDOR,
        "product": PRODUCT,
        # Primary email (Spec v2.6 s.13): the Delivery Check's Primary
        # email for this audit, or None when there is none (see
        # _run_record_primary_email). Never re-derived here.
        "primary_email": primary_email,
        "primary_email_source": primary_email_source,
        "primary_business_category": PRIMARY_CATEGORY,
        "website": (pages["website_url"] if pages else None),
        "website_home": (pages["home_url"] if pages else None),
        "service_page": (pages["service_url"] if pages else None),
        "meta_place_id": (listing["place_id"] if listing else None),
        # A recorded place ID is never overwritten (Spec s.13); one found
        # by text search (phone or website match) is reported here, with
        # how it was found in google_listing.place_id_source.
        "google_place_id": firm.get("google_place_id") or (
            google.place_id if google is not None and google.found else None),
        "google_listing": google_stored,
        "service_type": firm.get("service_type") or "not_set",
        # Spec v2.14 s.13 run-block fields: no_readable_website (true when
        # the firm is scored under the No readable website rule, s.5) and
        # access_reason (its Inability to Access Website Reason, null
        # otherwise); identity_not_confirmed (s.6.6). Both caps force D.
        "no_readable_website": bool(result.no_readable_website),
        "access_reason": result.access_reason if result.no_readable_website else None,
        "identity_not_confirmed": bool(result.identity_not_confirmed),
        # Spec v2.25 s.5: strong listing (yes / no; None when not applicable) and its platform.
        # Spec v2.25 s.5: the yes/no and the platform only (never the rating or review figures).
        "strong_listing": result.strong_listing == "yes",
        "strong_listing_platform": result.strong_listing_platform if result.strong_listing == "yes" else None,
        # The label names the spec_version the audit is stamped with (it was
        # hardcoded "Spec v2.14" until 2026-12-11, also on v2.15 audits).
        "harness": "run_audit.py (Spec v%s); harness test only — no Report Card issued"
        % SPEC_VERSION
        + ("; output %s" % os.path.basename(out_root.rstrip("/"))
           if out_root else ""),
        # The loader's evidence_source: run file path + run id (Agg. s.2).
        "evidence_source": os.path.relpath(
            os.path.join(out_dir, audit_filename), HERE),
    }
    audit_data = {"run": run_record,
                  "rows": audit_data_rows(result, firm, source_map, defs)}
    with open(os.path.join(out_dir, audit_filename), "w", encoding="utf-8") as fh:
        json.dump(audit_data, fh, indent=2, sort_keys=False)
    summary = result.as_dict()
    summary["run"] = run_record
    summary["notes"] = notes
    if gy is not None:
        summary["google_yelp"] = {
            "yelp": ({"accessible": bool(gy["yelp"].get("accessible")),
                      "url": gy["yelp"].get("url"),
                      "yelp_business_id": gy["yelp"].get("yelp_business_id"),
                      "found_by": gy["yelp"].get("found_by"),
                      "platform_status": gy["yelp"].get("platform_status"),
                      "checked_at": gy["yelp"].get("checked_at"),
                      "method": "yelp-api"}
                     if gy["yelp"].get("yelp_api") else
                     {"accessible": bool(gy["yelp"].get("accessible")),
                      "url": gy["yelp"].get("url"),
                      "rating": gy["yelp"].get("rating"),
                      "count": gy["yelp"].get("count")}),
            "google": google_stored or {"status": "not_checked"},
            "reviews": {"source": gy["reviews"].get("source"),
                        "accessible": bool(gy["reviews"].get("accessible")),
                        "url": gy["reviews"].get("url"),
                        "reviews_read": gy["reviews"].get("reviews_read"),
                        "negative_count": gy["reviews"].get("negative_count")},
        }
    with open(os.path.join(out_dir, summary_filename), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, sort_keys=False)
    not_accessible = [
        {"item_id": r.item_id, "label": r.label, "category": r.category,
         "evidence": r.evidence}
        for r in result.rows
        if r.row_type == "Item" and _not_read(r.result, r.evidence)]
    human_review = {
        "run": run_record,
        "needs_human": bool(result.human_review) or result.unverified,
        "human_review_rows": [r.as_dict() for r in result.human_review],
        "not_accessible_items": not_accessible,
        "notes": notes,
    }
    with open(os.path.join(out_dir, human_review_filename), "w", encoding="utf-8") as fh:
        json.dump(human_review, fh, indent=2, sort_keys=False)
    if delivery is not None:
        with open(os.path.join(out_dir, delivery_filename),
                  "w", encoding="utf-8") as fh:
            json.dump(delivery, fh, indent=2, sort_keys=False)
    # Phones seen per source (Spec v2.32 change 4).
    if firm.get("_phones_record"):
        with open(os.path.join(out_dir, "%s__phones.json" % prefix), "w", encoding="utf-8") as fh:
            json.dump(firm["_phones_record"], fh, indent=2, sort_keys=False)
    # Places named on the website (Spec v2.24 s.13): stored, not scored.
    with open(os.path.join(out_dir, "%s__places.json" % prefix), "w", encoding="utf-8") as fh:
        prec = (pages or {}).get("_places_record") if isinstance(pages, dict) else None
        json.dump(prec or places_record(firm, pages), fh, indent=2, sort_keys=False)
    return summary


def places_record(firm: dict, pages) -> dict:
    """Spec v2.24 s.13: the Texas places, counties and ZIPs the pages read name, the firm's address
    apart from them. A firm whose website could not be read gets a record that says so ("no place
    data"), never an empty list read as "names no places"."""
    from aisharc_harness.rules import area_extract as AX
    if pages and (pages.get("home_text") or pages.get("home_html")):
        page_list, failed = AX.pages_from_audit(pages)
        try:
            rec = AX.extract(page_list, failed, pages.get("home_url") or "")
            rec["note"] = None
        except Exception as exc:  # reading places never stops an audit or a run
            rec = {"extractor_version": AX.EXTRACTOR_VERSION, "pages_read": len(page_list), "pages_failed": failed,
                   "sa_places": None, "sa_counties": None, "sa_zips_explicit": None,
                   "note": "no place data: place reading failed (%s)" % type(exc).__name__}
    else:
        rec = {"extractor_version": AX.EXTRACTOR_VERSION, "pages_read": 0, "pages_failed": 0,
               "sa_places": None, "sa_counties": None, "sa_zips_explicit": None,
               "note": "no place data: no readable website"}
    rec["firm_id"] = firm["firm_id"]
    rec["checked_at"] = CHECKED_AT
    return rec


# ---------------------------------------------------------------------------
# Validation (DESIGN.md s.8)
# ---------------------------------------------------------------------------


def _not_read(result: str, evidence: str) -> bool:
    """True for an Item the audit could not read: 'Not accessible' before Spec v2.17, and from v2.17
    a Missing whose note starts with the engine's NOT_READ_PREFIX."""
    return result == "Not accessible" or (result == "Missing" and (evidence or "").startswith(_NOT_READ_PREFIX))


def validate(defs: Definitions) -> bool:
    """Dummy + Airtron validation, through the runner's own scoring path.

    Dummy (Example Heating, Final Rev 6 evidence, re-scored under Spec
    v2.14 points allocation v3): the figures in test_dummy_scoring.EXPECTED
    (see EXPECTED; 57 rows under v2.25, deterministic).
    Airtron (recorded 25 Oct 2026 evidence): the evidence-backed results
    reproduce (C1.1 Missing, C4.2 Not accessible; C3.2 Not checked). The
    two test files are also run as subprocesses so their own assertions
    execute."""
    import subprocess
    # The validation checks the Item logic, which decides Not accessible before the v2.17 relabelling.
    os.environ["AISHARC_NOT_ACCESSIBLE_AS_MISSING"] = "0"
    ok = True
    for test_file in ("tests/test_dummy_scoring.py",
                      "tests/test_airtron_validation.py"):
        proc = subprocess.run([sys.executable, test_file],
                              capture_output=True, text=True, cwd=HERE)
        print("--- %s (exit %d) ---" % (test_file, proc.returncode))
        print(proc.stdout.strip())
        if proc.returncode != 0:
            print(proc.stderr.strip())
            ok = False

    sys.path.insert(0, os.path.join(HERE, "tests"))
    import test_dummy_scoring as dummy
    import test_airtron_validation as airtron

    r1 = score_audit("Example Heating & Air Conditioning",
                     QUERY, "Example Town, TX 75000", "2026-11-03",
                     dummy.ev, defs)
    r2 = score_audit("Example Heating & Air Conditioning",
                     QUERY, "Example Town, TX 75000", "2026-11-03",
                     dummy.ev, defs)
    deterministic = json.dumps(r1.as_dict(), sort_keys=True) == \
        json.dumps(r2.as_dict(), sort_keys=True)
    print("--- dummy through the runner's scoring path ---")
    print("grade=%s points=%d/100 high=%d passed=%d rows=%d "
          "deterministic=%s"
          % (r1.grade, r1.total_points,
             r1.high_issues, r1.passed_items, len(r1.rows), deterministic))
    want = dummy.EXPECTED
    if not (r1.grade == want["grade"] and r1.total_points == want["points"]
            and r1.high_issues == want["high"]
            and r1.passed_items == want["passed"] and len(r1.rows) == 57
            and deterministic):
        print("DUMMY VALIDATION FAILED")
        ok = False
    else:
        print("DUMMY VALIDATION PASSED")

    ev = airtron.airtron_evidence()
    ra = score_audit("Airtron Heating & Air Conditioning", QUERY, TOWN_ZIP,
                     "2026-10-25", ev, defs)
    by_item = {r.item_id: r for r in ra.rows if r.row_type == "Item"}
    by_s4 = {r.item_id: r for r in ra.section_4_suggestions}
    print("--- Airtron evidence-backed results through the runner ---")
    for item_id, (want_result, _note) in airtron.EVIDENCE_BACKED_ITEMS.items():
        got = by_item[item_id].result
        print("  %s: engine=%s expected=%s %s"
              % (item_id, got, want_result, "OK" if got == want_result else "MISMATCH"))
        if got != want_result:
            ok = False
    for item_id, (want_result, _note) in airtron.EVIDENCE_BACKED_SUGGESTIONS.items():
        got = by_s4[item_id].result
        print("  %s (Section 4 Ranking Suggestion): engine=%s expected=%s %s"
              % (item_id, got, want_result, "OK" if got == want_result else "MISMATCH"))
        if got != want_result:
            ok = False
    print("AIRTRON VALIDATION %s" % ("PASSED" if ok else "FAILED"))
    return ok


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------


# Google reads per firm_id for this process: the closed-status check reads
# Google first and the audit reuses that read (one Places call per firm).
# In memory only — Google's figures never leave this process (Spec s.4).
def sanitise_yelp(text, yelp, keep=()):
    """Remove Yelp API values (name, phone, categories) from a text before it
    is written. Texts in `keep` (the firm's own page URLs) are left alone."""
    if not text or not yelp:
        return text
    out = text
    held = {}
    for i, k in enumerate(sorted({k for k in keep if k}, key=len, reverse=True)):
        if k in out:
            token = "\x00KEEP%d\x00" % i
            held[token] = k
            out = out.replace(k, token)
    vals = [yelp.get("name"), yelp.get("phone")] + list(yelp.get("categories") or [])
    for val in sorted((str(v) for v in vals if v and len(str(v)) >= 4), key=len, reverse=True):
        out = out.replace(val, "[Yelp value not stored]")
    for token, k in held.items():
        out = out.replace(token, k)
    return out


_GOOGLE_READS: dict = {}
# Firms whose sources disagree on whether they are closed (Spec v2.13 s.13
# 'Firm status': the review queue; the firm is not marked closed).
_CLOSURE_REVIEW: list = []


def google_read_for(firm: dict, phones=None, websites=None, street=None):
    """The firm's Google read (google_places.GoogleRead), cached per firm.
    The firm record's phone and website, plus any read from the website,
    are the place-ID match keys (Spec s.13 'Google place ID')."""
    fid = firm.get("firm_id")
    phones = [p for p in [firm.get("phone_recorded"), firm.get("phone")] +
              list(phones or []) if p]
    websites = [w for w in [firm.get("website")] + list(websites or []) if w]
    town = firm.get("town") or TOWN
    read = _GOOGLE_READS.get(fid)
    if read is None:
        read = GP.read_google_listing(firm["name"], town,
                                      firm.get("google_place_id"),
                                      phones, websites, street=street)
    else:
        read = GP.reresolve(read, firm["name"], town, phones, websites, street=street)
    _GOOGLE_READS[fid] = read
    return read


def closure_check(firm: dict) -> dict | None:
    """Spec v2.13 s.5: a closed firm is not audited. Reads the firm's Meta
    place listing and its Google business status (Places API) before any
    audit work. Returns {"firm_status", "source", "checked_at"} when a
    readable source shows the firm permanently or temporarily closed and
    no readable source shows it open, else None (open, or no readable
    source — an unreadable source never marks a firm closed). When sources
    disagree the firm is not marked closed and the disagreement goes to the
    review queue (_CLOSURE_REVIEW, written to closed-firms.json)."""
    notes: list = []
    listing = fetch_listing(firm.get("meta_place_id") or firm.get("place_id"),
                            notes, firm.get("meta_place_record"))
    statuses = {}
    if listing:
        if listing.get("is_permanently_closed"):
            statuses["Meta place listing"] = "permanently closed"
        elif listing.get("is_temporarily_closed"):
            statuses["Meta place listing"] = "temporarily closed"
        else:
            statuses["Meta place listing"] = "open"
    google = google_read_for(firm)
    if google.found and google.business_status:
        # The result only (open / closed) is recorded, with the place ID.
        statuses["Google business status (place %s)" % google.place_id] = \
            google.business_status
    closed = {s: v for s, v in statuses.items() if v != "open"}
    if not closed:
        return None
    if len(set(statuses.values())) > 1:
        _CLOSURE_REVIEW.append({
            "firm_id": firm["firm_id"], "name": firm.get("name"),
            "statuses": statuses, "checked_at": RUN_DATE,
            "reason": "sources disagree on whether the firm is closed; not "
                      "marked closed by the audit (Spec v2.13 s.5, s.13)"})
        return None
    return {"firm_id": firm["firm_id"], "name": firm.get("name"),
            "firm_status": next(iter(closed.values())),
            "source": "; ".join(sorted(closed)),
            "checked_at": RUN_DATE}


def carried_readings(firm_id: str, query_id: str) -> dict:
    """Spec v2.36 s.4.3 rule 2c: {item_id: {result, date, note}} — the firm's latest Item rows with no read
    gap from its audits of the same query in the last 45 days (never a row that was itself carried over).
    Empty when DATABASE_URL is not set (tests, offline runs) or the database cannot be read."""
    if not os.environ.get("DATABASE_URL") or not firm_id or not query_id:
        return {}
    try:
        import psycopg
        with psycopg.connect(os.environ["DATABASE_URL"]) as con, con.cursor() as cur:
            cur.execute(
                """select distinct on (split_part(r.item, ' ', 1)) split_part(r.item, ' ', 1), r.result,
                          to_char(a.checked_at at time zone 'America/Chicago', 'DD Mon YYYY'), r.evidence_note
                     from public.audits a join public.audit_rows r using (audit_id)
                    where a.firm_id = %s and a.query_id = %s and r.row_type = 'Item'
                      and a.spec_version in ('2.29', '2.35', '2.36') and not coalesce(a.unverified, false)
                      and a.checked_at > now() - make_interval(days => %s)
                      and r.gap_side is null and coalesce(r.evidence_note, '') not like 'Carried over from%%'
                    order by split_part(r.item, ' ', 1), a.checked_at desc""",
                (firm_id, query_id, 45))
            return {code: {"result": res, "date": date, "note": note or ""} for code, res, date, note in cur.fetchall()}
    except Exception as exc:  # noqa: BLE001 — the audit goes on without carry-over
        print("carry-over lookup failed for %s: %s" % (firm_id, str(exc)[:200]))
        return {}


def run_all(firm_ids: list | None = None, resume: bool = False,
            out_root_override: str | None = None,
            firms_file: str = "firms.json",
            discovery_file: str | None = "discovery.json") -> dict:
    """Run the firms and write runs/<date>/ (or out_dir when given).
    Returns the run summary.

    With resume=True, a firm whose <prefix>__summary.json already exists
    in the output dir (same date and spec version) is skipped — the run is
    idempotent, so a killed run can be resumed instead of restarted.
    firms_file selects the registry (study-firms.json for the 861-firm
    study, leaving the original 19-firm firms.json untouched);
    discovery_file None means no discovery overrides (study firms carry
    their website/place_id in the registry itself)."""
    defs = load_audit_definitions()
    with open(os.path.join(HERE, firms_file), encoding="utf-8") as fh:
        registry = json.load(fh)
    if discovery_file:
        with open(os.path.join(HERE, discovery_file), encoding="utf-8") as fh:
            discovery = json.load(fh).get("discovered", {})
    else:
        discovery = {}
    firms = registry["firms"]
    if firm_ids:
        wanted = set(firm_ids)
        firms = [f for f in firms if f["firm_id"] in wanted]
        missing = wanted - {f["firm_id"] for f in firms}
        if missing:
            print("WARNING: unknown firm ids: %s" % ", ".join(sorted(missing)))
    out_root = out_root_override or os.path.join(HERE, "runs", RUN_DATE)
    os.makedirs(out_root, exist_ok=True)

    summaries = []
    closed = []
    excluded = []
    for firm in firms:
        fid = firm["firm_id"]
        if firm.get("website"):
            firm["website"] = with_scheme(firm["website"])
        if (firm.get("service_type") or "not_set") == "commercial":
            # Spec v2.14 s.13: a commercial-only firm is left out of
            # residential queries, audits and rankings (the three standard
            # tasks are residential). It stays in the central firm list.
            print("== %s (%s) == not audited: service type commercial"
                  % (firm["name"], fid))
            excluded.append({"firm_id": fid, "name": firm.get("name"),
                             "service_type": "commercial",
                             "reason": "commercial-only firm; left out of "
                             "residential audits and rankings (Spec v2.14 s.13)",
                             "checked_at": RUN_DATE})
            continue
        status = closure_check(firm)
        if status:
            # Not audited: no files, no grade, not ranked (Spec v2.13 s.5).
            print("== %s (%s) == not audited: %s (%s)"
                  % (firm["name"], fid, status["firm_status"], status["source"]))
            closed.append(status)
            continue
        existing = find_output_file(os.path.join(out_root, fid), "summary")
        if resume and existing and os.path.exists(existing):
            try:
                with open(existing, encoding="utf-8") as fh:
                    done = json.load(fh)
                if done.get("date_checked") == RUN_DATE and \
                        done.get("spec_version") == SPEC_VERSION:
                    print("== %s (%s) == skipped (already done %s)"
                          % (firm["name"], fid, RUN_DATE))
                    done["firm_id"] = fid
                    done["town"] = firm.get("town") or TOWN
                    done["group_2026"] = firm.get("group_2026")
                    done["rank_2026"] = firm.get("rank_2026")
                    summaries.append(done)
                    continue
            except (ValueError, KeyError):
                pass
        print("== %s (%s) ==" % (firm["name"], fid))
        disc = discovery.get(fid, {})
        try:
            evidence, source_map, notes, pages, listing, gy = build_evidence(
                firm, disc, RUN_DATE)
            delivery = check_delivery(pages, firm, RUN_DATE)
            # Spec v2.36 s.4.3 rule 2c: the firm's last good readings from the last 45 days.
            evidence["carried_over"] = carried_readings(
                fid, build_query_id(derive_trade(firm), firm.get("town") or TOWN,
                                    firm.get("town_zip") or ZIP, derive_task_number(firm, QUERY)))
            result = score_audit(firm["name"], QUERY, TOWN_ZIP, RUN_DATE,
                                 evidence, defs, spec_version=SPEC_VERSION)
            out_dir = os.path.join(out_root, fid)
            summary = write_firm_outputs(out_dir, firm, disc, result,
                                         source_map, notes, defs, pages,
                                         listing, gy, out_root, delivery)
        except Exception as exc:  # noqa: BLE001 — one firm must not stop the batch
            import traceback
            traceback.print_exc()
            print("  AUDIT FAILED for %s: %s: %s (no audit written; the rest of "
                  "the batch continues)" % (fid, type(exc).__name__, exc))
            continue
        summary["firm_id"] = fid
        summary["town"] = firm.get("town") or TOWN
        summary["group_2026"] = firm.get("group_2026")
        summary["rank_2026"] = firm.get("rank_2026")
        summaries.append(summary)
        print("  grade=%s points=%d/100 high=%d passed=%d "
              "human_review=%d not_accessible_items=%d"
              % (result.grade or "(unverified)", result.total_points,
                 result.high_issues,
                 result.passed_items, len(result.human_review),
                 sum(1 for r in result.rows
                     if r.row_type == "Item" and _not_read(r.result, r.evidence))))
        F.polite_sleep()

    # Eligible ranking (Spec v2.14 s.8): every graded firm (A-D, including
    # firms capped at D for No readable website or identity not
    # confirmed — ranked on their points with the flag beside the name);
    # an unverified audit (no grade) is not ranked. By total points desc,
    # then fewest High, then the 2026 rank as a tiebreak. Ranked WITHIN
    # each town. eligible_count is the town's eligible count.
    from aisharc_harness.rules.engine import percentile_rank, top_percent
    eligible = []
    towns = {}
    for s in summaries:
        towns.setdefault(s.get("town") or TOWN, []).append(s)
    for town_summaries in towns.values():
        town_eligible = [s for s in town_summaries if s["grade"]]
        town_eligible.sort(key=lambda s: (
            -s["total_points"], s["high_issues"],
            s["rank_2026"] if s["rank_2026"] is not None else 99))
        for i, s in enumerate(town_eligible, start=1):
            s["eligible_rank"] = i
            s["eligible_count"] = len(town_eligible)
            s["top_percent"] = top_percent(i, len(town_eligible))
            s["percentile"] = percentile_rank(i, len(town_eligible))
        eligible.extend(town_eligible)
    for s in summaries:
        if not s["grade"]:
            s["eligible_rank"] = None
            s["eligible_count"] = len(
                [t for t in towns.get(s.get("town") or TOWN, [])
                 if t["grade"]])
            s["top_percent"] = None
            s["percentile"] = None
    # Re-write the summaries with the ranking attached. Use the exact
    # run-record prefix: one firm dir can hold several audits (different
    # query_id under audit-per-query), so the first-sorted file is the
    # WRONG file for a later query.
    for s in summaries:
        path = find_output_file_for_run(
            os.path.join(out_root, s["firm_id"]), "summary",
            s.get("run") or {})
        if path is None:
            raise FileNotFoundError(
                "no summary file found for %s in %s"
                % (s["firm_id"], out_root))
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(s, fh, indent=2, sort_keys=False)

    # Closed firms are recorded for the firm list (firm_status), never audited.
    with open(os.path.join(out_root, "closed-firms.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"spec": "v2.13 s.5", "closed": closed,
                   # Sources that disagree on closure: for a person to
                   # decide (Spec s.13 'Firm status'); not marked closed.
                   "review_queue": [r for r in _CLOSURE_REVIEW
                                    if r["firm_id"] in {f["firm_id"] for f in firms}]},
                  fh, indent=2)
    # Commercial-only firms are recorded, never audited (Spec v2.14 s.13).
    with open(os.path.join(out_root, "excluded-firms.json"), "w",
              encoding="utf-8") as fh:
        json.dump({"spec": "v2.14 s.13", "excluded": excluded}, fh, indent=2)
    report = write_run_report(out_root, summaries, eligible)
    return {"out_root": out_root, "summaries": summaries,
            "eligible": eligible, "closed": closed, "excluded": excluded,
            "report": report}


def write_run_report(out_root: str, summaries: list, eligible: list) -> str:
    """run-report.md: what was run, what was found, what could not be
    read, and what needs a human decision. Harness test, not a card."""
    lines = []
    # The study output root is runs/2026-11-14-study/audits/ — "study" is
    # in the run-dir name, not in the audits/ basename, so test the whole
    # path, not the basename.
    is_study = "study" in out_root
    if is_study:
        lines.append("# Texas HVAC correlation study — audit run (Stage 2a)")
        lines.append("")
        lines.append("**Run date:** %s · **Run id:** %s · **Spec:** v%s · "
                     "**Query:** %s"
                     % (RUN_DATE, RUN_ID, SPEC_VERSION, QUERY))
        lines.append("")
        lines.append("**Spec v%s (100-point model):** %d scored Items, %d rows "
                     "(%d Category results + %d Items + %d Ranking Suggestions); "
                     "no Gate rows; no Grade F — "
                     % (SPEC_VERSION, ITEM_ROWS, ROWS_TOTAL, CATEGORY_ROWS,
                        ITEM_ROWS, SUGGESTION_ROWS) +
                     "No readable website and identity not confirmed cap the "
                     "grade at D. Eligible ranks are WITHIN each town.")
        lines.append("")
        lines.append("**A#1 Air (a-1-air, Lewisville):** also audited in r3 "
                     "for Coppell (firm_id a1-air). This study audit is a "
                     "fresh audit for Lewisville; the analysis should note "
                     "it holds both an r3 audit and a study audit.")
        lines.append("")
        lines.append("Harness test only. No Report Card was issued to any "
                     "firm, no firm was contacted. Grades below are the "
                     "harness's fresh-audit output for this run, not client "
                     "grades. Eligible ranks are WITHIN each town.")
        lines.append("")
    else:
        lines.append("# AI Sharc harness — 19-firm test run")
        lines.append("")
    if "r2" in os.path.basename(out_root.rstrip("/")):
        lines.append("**Re-run r2 — Google/Yelp reader wired in "
                     "(Yelp listing + Birdeye reviews; Google still has no "
                     "independent read). First run: runs/2026-11-11/.**")
        lines.append("")
    if "2026-11-13" in os.path.basename(out_root.rstrip("/")):
        lines.append("**Run r3 — production-fields plan built (13 Nov 2026): "
                     "MUSE-SPARK agent observation (one call per query/town, "
                     "LLM scorer, one muse-observation.json per firm), "
                     "delivery-check output (Spec s.4.2), run id + "
                     "evidence_source in the run record, DB tables + loader. "
                     "Previous runs: r1 runs/2026-11-11/ (all 19 F, 0 "
                     "eligible), r2 runs/2026-11-11-r2/ (2 eligible).**")
        lines.append("")
    if not is_study:
        lines.append("**Run date:** %s · **Spec:** v%s · **Query:** %s · "
                     "**Town + ZIP:** %s" % (RUN_DATE, SPEC_VERSION, QUERY, TOWN_ZIP))
        lines.append("")
        lines.append("Harness test only. No Report Card was issued to any firm, "
                     "no firm was contacted, and the 25 Oct 2026 results were "
                     "used as historical evidence only (Spec s.4.3 rule 9). "
                     "Grades below are the harness's fresh-audit output for "
                     "this run, not client grades.")
        lines.append("")
    lines.append("## Validation")
    lines.append("")
    lines.append("Run `python3 run_audit.py --validate` for the current "
                 "validation output. The dummy firm scores 74/100, Grade A, "
                 "7 High, 20 passed Items, 48 rows, deterministic; the "
                 "Airtron recorded evidence reproduces the evidence-backed "
                 "results (C1.1 Missing, C4.2 Not accessible; C3.2 Not "
                 "checked as the Section 4 Ranking Suggestion).")
    lines.append("")
    lines.append("## Results")
    lines.append("")
    if is_study:
        from collections import Counter
        dist = Counter(s["grade"] for s in summaries)
        pts = Counter(s["total_points"] for s in summaries)
        lines.append("**Grade distribution:** %s"
                     % ", ".join("%s: %d" % (g, dist.get(g, 0))
                                 for g in ("A", "B", "C", "D", "")))
        lines.append("")
        lines.append("(\"\" = unverified, no grade.) No readable website: %d; "
                     "identity not confirmed: %d."
                     % (sum(1 for s in summaries if s.get("no_readable_website")),
                        sum(1 for s in summaries if s.get("identity_not_confirmed"))))
        lines.append("")
        lines.append("**Total points (out of 100): min %d, max %d.**"
                     % (min(pts) if pts else 0, max(pts) if pts else 0))
        lines.append("")
        lines.append("### Per-town completion")
        lines.append("")
        lines.append("| Town | Firms | Eligible (graded) |")
        lines.append("|---|---|---|")
        per_town = {}
        for s in summaries:
            per_town.setdefault(s.get("town") or "?", []).append(s)
        for town in sorted(per_town):
            ts = per_town[town]
            lines.append("| %s | %d | %d |"
                         % (town, len(ts),
                            sum(1 for s in ts if s["grade"])))
        lines.append("")
    lines.append("| Firm | Grade | Points | High | Passed Items | "
                 "Eligible rank | Flags |")
    lines.append("|---|---|---|---|---|---|---|")
    order = sorted(summaries, key=lambda s: (
        not s["grade"],
        -(s["total_points"]),
        s["high_issues"]))
    for s in order:
        rank = ("%d of %d" % (s["eligible_rank"], s["eligible_count"])
                if s.get("eligible_rank") else "— (unverified, not ranked)")
        lines.append("| %s | %s | %d/100 | %d | %d | %s | %s |"
                     % (s["firm"], s["grade"] or "(unverified)", s["total_points"],
                        s["high_issues"],
                        s["passed_items"], rank,
                        "; ".join(s.get("flags") or []) or "—"))
    lines.append("")
    if is_study:
        lines.append("Eligible firms: %d of %d (graded). Eligible ranks "
                     "are within each town (the correlation compares firms "
                     "in the same town); the pooled count above is a "
                     "statewide total only." % (len(eligible), len(summaries)))
    else:
        lines.append("Eligible firms: %d of %d (graded; flagged firms are "
                     "ranked on their points with the flag). The eligible "
                     "ranking is by total points, then fewest High, then "
                     "the 2026 rank as a tiebreak." % (len(eligible), len(summaries)))
    lines.append("")
    lines.append("## Google/Yelp reader")
    lines.append("")
    yelp_ok = [s for s in summaries
               if (s.get("google_yelp") or {}).get("yelp", {}).get("accessible")]
    reviews_ok = [s for s in summaries
                  if (s.get("google_yelp") or {}).get("reviews", {}).get("accessible")]
    g2_pass = [s for s in summaries
               if any(r.get("item_id") == "C2.2" and r["result"] == "Pass"
                      for r in s["rows"] if r["row_type"] == "Item")]
    lines.append("- **Yelp listing read for %d of %d firms** (browser page-text "
                 "service, or a Playwright rendered read where it is "
                 "unavailable; direct HTTP to yelp.com returns 403). The Yelp "
                 "description/specialties text is supporting evidence for "
                 "C2.2 install and repair (service-page only in v2.1), and "
                 "the Yelp rating is the second independent platform for "
                 "C1.1/C1.2." % (len(yelp_ok), len(summaries)))
    lines.append("- **Reviews read for %d of %d firms** (Birdeye profile, "
                 "republishing Google reviews, preferred; the firm's own "
                 "reviews page as fallback), for the customer review analysis only "
                 "(C1.3 retired in Spec v2.19)." % (len(reviews_ok), len(summaries)))
    lines.append("- **C2.2 passes for %d of %d firms** (first run: 0/19)."
                 % (len(g2_pass), len(summaries)))
    google_ok = [s for s in summaries
                 if ((s.get("google_yelp") or {}).get("google") or {}).get("status") == "found"]
    lines.append("- **Google listing read for %d of %d firms** through the "
                 "Google Places API (place details; place ID recorded, or "
                 "found by text search and accepted only on a phone or "
                 "website match). Only the place ID, the per-Item result, "
                 "the Maps link and checked_at are stored (Spec v2.14 s.4)."
                 % (len(google_ok), len(summaries)))
    lines.append("")
    lines.append("## Agent observation (MUSE-SPARK)")
    lines.append("")
    obs_path = os.path.join(out_root, "muse-spark-observation.json")
    if os.path.exists(obs_path):
        with open(obs_path, encoding="utf-8") as fh:
            run_obs = json.load(fh)
        lines.append("- **Agent call:** response %s, %d web_search calls, "
                     "%d results, %d citations from %d distinct URLs, "
                     "cost $%.4f; scorer calls $%.4f; total $%.4f."
                     % (run_obs.get("response_id"),
                        run_obs.get("web_search_calls", 0),
                        run_obs.get("web_search_results", 0),
                        run_obs.get("url_citation_count", 0),
                        len(run_obs.get("distinct_urls") or []),
                        run_obs.get("cost_usd", 0) or 0,
                        run_obs.get("scorer_total_cost_usd", 0) or 0,
                        run_obs.get("total_cost_usd", 0) or 0))
        lines.append("- **Firms named by the agent (%d of %d):** %s."
                     % (len(run_obs.get("firms_named") or []),
                        len(summaries),
                        ", ".join(run_obs.get("firms_named") or []) or "none"))
        lines.append("- **Named, not in the cohort:** %s."
                     % (", ".join(run_obs.get("firms_named_not_in_cohort") or [])
                        or "none"))
        union = set()
        per_firm = []
        for s in summaries:
            opath = os.path.join(out_root, s["firm_id"],
                                 "muse-observation.json")
            if os.path.exists(opath):
                with open(opath, encoding="utf-8") as fh:
                    obs = json.load(fh)
                passed = [i["item_id"] for i in obs["items"]
                          if i["result"] == "Pass"]
                union.update(passed)
                per_firm.append((s["firm"], len(passed), passed))
        lines.append("- **Items demonstrated by the agent (union across "
                     "named firms, %d):** %s."
                     % (len(union), ", ".join(sorted(union)) or "none"))
        for firm, n, passed in sorted(per_firm, key=lambda t: -t[1]):
            lines.append("  - %s: %d Items Pass (%s)."
                         % (firm, n, ", ".join(passed) or "none"))
        lines.append("- **The observation never changes the grade** "
                     "(Design s.9.3). It is recorded per firm in "
                     "muse-observation.json and loaded into "
                     "agent_observations / agent_observation_rows.")
    else:
        lines.append("- No agent observation in this run directory yet — "
                     "run `python3 run_agent.py --run` (one call per "
                     "query/town, then the scorer) before the run report "
                     "is final.")
    lines.append("")
    lines.append("## Delivery check (Spec s.4.2)")
    lines.append("")
    dc = []
    for s in summaries:
        dpath = find_output_file_for_run(
            os.path.join(out_root, s["firm_id"]), "delivery-check",
            s.get("run") or {})
        if dpath and os.path.exists(dpath):
            with open(dpath, encoding="utf-8") as fh:
                dc.append(json.load(fh))
    if dc:
        n_email = sum(1 for d in dc if d.get("primary_email")
                      not in ("", "None", "Multiple"))
        n_prohib = sum(1 for d in dc if d.get("notice_type") == "prohibiting")
        n_style = sum(1 for d in dc if d.get("notice_type") == "address-notice")
        n_allowed = sum(1 for d in dc if d.get("delivery_route") == "advertising email allowed")
        lines.append("- **Delivery check written for %d of %d firms.** "
                     "Primary email found for %d; prohibiting "
                     "do-not-harvest term for %d; address notice for %d; "
                     "advertising email allowed for %d (Spec v2.28; subject "
                     "to opt-outs on the firm record)."
                     % (len(dc), len(summaries), n_email, n_prohib, n_style, n_allowed))
        for d in dc:
            lines.append("  - %s: primary email %s; notice %s; route %s."
                         % (d["firm"], d.get("primary_email") or "none",
                            d.get("notice_type"), d.get("delivery_route")))
    else:
        lines.append("- No delivery-check output in this run directory.")
    lines.append("")
    lines.append("## What could not be read (remaining systematic gaps)")
    lines.append("")
    lines.append("- **BBB (C3.2, a Section 4 Ranking Suggestion, not "
                 "scored):** from Spec v2.19 bbb.org and BBB data are not "
                 "read; C3.2 is Not checked and gives the BBB profile link.")
    lines.append("- **No headless-browser renderer is installed**, so the "
                 "rendered-page read of the two-method rule (Spec s.4.1.1) "
                 "is recorded as not attempted, not as a failure. A site "
                 "whose initial HTML fails therefore has no readable text "
                 "in this run, and the audit is unverified for that firm "
                 "(no grade assigned until a re-check verifies the site), "
                 "not flagged No readable website.")
    lines.append("- **Google listing (Spec v2.14 s.4):** read through the "
                 "Google Places API when GOOGLE_PLACES_API_KEY is set; "
                 "without it, or when a call fails or the place ID goes to "
                 "the review queue, Google is Not accessible for G1, G6.1, "
                 "C1.1, C1.2, C1.4, C5.1, C5.2 and C6.1 (G6.1 Not confirmed).")
    lines.append("- **Meta place feed (G6.2):** read by Meta place ID only; "
                 "a firm with no place ID is Not confirmed (the area feed "
                 "is not known to have been checked).")
    lines.append("- **Yelp (G6.3):** web search; the page is read with the "
                 "browser page-text service, or a Playwright rendered read "
                 "where that service is unavailable. An empty or failed "
                 "search, or a block or CAPTCHA, is Not confirmed, not "
                 "Missing.")
    lines.append("- **S9 Bing Places and Apple Maps:** Not checked for every "
                 "firm (no automatic check yet).")
    lines.append("")
    lines.append("## Human-review queue")
    lines.append("")
    for s in order:
        flagged = [r for r in s["rows"] if r["human_review"]]
        na = [r for r in s["rows"]
              if r["row_type"] == "Item" and _not_read(r["result"], r.get("evidence", ""))]
        lines.append("### %s — %s, %d/100, %d High"
                     % (s["firm"], s["grade"] or "(unverified)", s["total_points"],
                        s["high_issues"]))
        lines.append("")
        if flagged:
            for r in flagged:
                lines.append("- **%s** (%s): %s"
                             % (r["label"], r["row_type"], r["review_reason"]))
        else:
            lines.append("- No human-review flags.")
        if na:
            lines.append("- Not accessible Items (%d): %s."
                         % (len(na), ", ".join(
                             r["item_id"] for r in na)))
        lines.append("")
    lines.append("## Per-firm notes")
    lines.append("")
    for s in order:
        lines.append("### %s" % s["firm"])
        lines.append("")
        for note in s.get("notes", []):
            lines.append("- %s" % note)
        lines.append("")
    path = os.path.join(out_root, "run-report.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Sharc harness runner")
    parser.add_argument("--validate", action="store_true",
                        help="dummy + Airtron validation only")
    parser.add_argument("--run", action="store_true",
                        help="run the firms in the firms file "
                        "(default: the 19-firm test)")
    parser.add_argument("--firms", default="",
                        help="comma-separated firm ids (subset of the firms file)")
    parser.add_argument("--firms-file", default="firms.json",
                        help="firm registry file (default firms.json; "
                        "study-firms.json for the 861-firm study)")
    parser.add_argument("--discovery-file", default="discovery.json",
                        help="discovery overrides file; pass NONE for no "
                        "discovery overrides (study runs)")
    parser.add_argument("--resume", action="store_true",
                        help="skip firms whose <prefix>__summary.json "
                        "already exists for this date and spec version")
    parser.add_argument("--out-dir", default="",
                        help="output root (default runs/<RUN_DATE>); use "
                        "runs/2026-11-11-r2 for a re-run that must not "
                        "overwrite the first run")
    parser.add_argument("--vendor", default=VENDOR,
                        help="Vendor (corporation) that gathered the audit "
                        "data. Spec v2.14: must be AI Sharc (agent audits "
                        "retired 2026-11-28)")
    parser.add_argument("--product", default=PRODUCT,
                        help="Product (tool/agent) that gathered the audit "
                        "data. Spec v2.14: must be harness (agent audits "
                        "retired 2026-11-28)")
    args = parser.parse_args()
    try:
        set_agent_context(args.vendor, args.product)
    except ValueError as exc:
        parser.error(str(exc))
    if args.validate:
        defs = load_audit_definitions()
        ok = validate(defs)
        sys.exit(0 if ok else 1)
    if args.run:
        firm_ids = [f.strip() for f in args.firms.split(",") if f.strip()] \
            or None
        result = run_all(firm_ids, resume=args.resume,
                         out_root_override=args.out_dir or None,
                         firms_file=args.firms_file,
                         discovery_file=(None if args.discovery_file == "NONE"
                                         else args.discovery_file))
        print()
        print("Run complete. Outputs in %s" % result["out_root"])
        print("Report: %s" % result["report"])
        return
    parser.print_help()
    sys.exit(2)


if __name__ == "__main__":
    main()
