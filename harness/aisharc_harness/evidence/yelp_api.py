"""Yelp listing reader through the Yelp Places API (formerly Fusion) — AI Sharc harness.

Added 2026-12-09 (Tim: run the Yelp Places API from Railway; trial key in the
AI-Sharc harness service as YELP_API_KEY). It is the API route next to the
web-search + rendered-page route in google_yelp.py, which stays as it is.

How a firm's Yelp listing is found (at most two calls per firm):
  1. Phone search (/v3/businesses/search/phone) with the firm's primary
     phone. A result is accepted only when its phone equals the firm's.
  2. Only when the phone search finds nothing: a business search for the
     firm's name in its town (/v3/businesses/search). A result is accepted
     only when its phone matches the firm's, or (no phone on the result) its
     normalised name matches exactly. A name match alone never accepts a
     result that has a different phone. Several accepted results -> review.

From Spec v2.26 (Tim, 2026-12-16) there is no review: closed listings are
dropped; a listing with a close name and the firm's address but another
phone is the firm's listing (phone_differs); several candidates are settled
by name, then address, then as duplicates (most reviews); a failed call is
retried once, then not_checked with a reason starting YELP-API-FAILED.

Statuses: found / not_found / not_checked (no key, or a call failed twice).

STORAGE: Yelp's API terms limit storing Yelp content. Only the Yelp business
ID and URL, how they were found, and checked_at are meant to be written
(YelpRead.stored()). Rating, review count, categories, name and phone live on
the YelpRead object in memory for the caller to use; whether and how long
they may be kept is a decision for Tim before any of it goes to the
database. The key is sent in the Authorization header, never in a URL, and
never logged or put in a reason.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..rules.engine import norm_phone, norm_text

API_KEY_ENV = "YELP_API_KEY"
BASE = "https://api.yelp.com/v3"
TIMEOUT_S = 30


def api_key() -> Optional[str]:
    return os.environ.get(API_KEY_ENV) or None


def now_iso() -> str:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Chicago")).isoformat(timespec="seconds")
    except Exception:  # noqa: BLE001
        return datetime.now().astimezone().isoformat(timespec="seconds")


def _request(path: str, params: Dict[str, Any], key: str) -> tuple:
    """One GET. Returns (status, parsed JSON or None, reason).
    Tests replace this function; no live call is made in tests."""
    import requests
    try:
        r = requests.get(BASE + path, params=params, timeout=TIMEOUT_S,
                         headers={"Authorization": "Bearer " + key, "Accept": "application/json"})
    except Exception as exc:  # noqa: BLE001
        return None, None, "request failed (%s)" % type(exc).__name__
    try:
        data = r.json()
    except ValueError:
        data = None
    return r.status_code, data, ""


_HTTP_MEANING = {400: "bad request", 401: "key not valid", 403: "key not allowed (trial not active or plan limit)",
                 404: "not found", 429: "rate or daily limit reached"}


def _http_reason(status: Optional[int], reason: str, data: Any = None) -> str:
    if status is None:
        return "Yelp API %s" % (reason or "request failed")
    code = ""
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        code = data["error"].get("code") or ""
    return "Yelp API returned HTTP %d (%s)%s" % (status, _HTTP_MEANING.get(status, "error"),
                                                 (" " + code) if code else "")


def _e164(phone: Optional[str]) -> Optional[str]:
    d = norm_phone(phone or "")
    if not d:
        return None
    d = "".join(ch for ch in d if ch.isdigit())[-10:]
    return "+1" + d if len(d) == 10 else None


def _same_phone(a: Optional[str], b: Optional[str]) -> bool:
    ea, eb = _e164(a), _e164(b)
    return bool(ea and eb and ea == eb)


@dataclass
class YelpRead:
    status: str                       # found / not_found / not_checked
    reason: str = ""
    found_by: str = ""                # phone / name_address / name_search
    business_id: Optional[str] = None
    url: Optional[str] = None
    facts: Dict[str, Any] = field(default_factory=dict)   # in memory only
    candidates: int = 0
    calls: int = 0
    phone_differs: bool = False       # v2.26: found by name and address, another phone
    others: List[str] = field(default_factory=list)       # v2.26: duplicate listings' links
    settled_by: str = ""              # v2.26: single / name / address / duplicates
    checked_at: str = field(default_factory=now_iso)

    @property
    def found(self) -> bool:
        return self.status == "found"

    def stored(self) -> Dict[str, Any]:
        """What may be written to a file or the database."""
        return {"status": self.status, "found_by": self.found_by or None,
                "yelp_business_id": self.business_id, "yelp_url": self.url,
                "reason": self.reason or None, "checked_at": self.checked_at}


def _facts(b: dict) -> Dict[str, Any]:
    loc = b.get("location") or {}
    return {"name": b.get("name"), "phone": b.get("phone") or b.get("display_phone"),
            "rating": b.get("rating"), "review_count": b.get("review_count"),
            "categories": [c.get("title") for c in (b.get("categories") or []) if c.get("title")],
            "is_closed": b.get("is_closed"), "address": loc.get("address1"),
            "city": loc.get("city"), "zip": loc.get("zip_code")}


def _link(b: dict) -> Optional[str]:
    return (b.get("url") or "").split("?")[0] or None


# --- v2.26 matching rules (Spec v2.26 s.4, Yelp matching without review) ----

_SKIP_WORDS = {"llc", "inc", "co", "company", "houston", "tx", "and", "the"}


def _words(name: Optional[str]) -> List[str]:
    return [w for w in norm_text(name or "").split() if w and w not in _SKIP_WORDS]


def name_matches(cand: Optional[str], firm_name: str, aliases: Optional[List[str]] = None) -> bool:
    """Same name under the G1 normalisation, or one of the firm's aliases."""
    c = norm_text(cand or "")
    return bool(c) and any(c == norm_text(n) for n in [firm_name] + list(aliases or []) if n)


def name_close(cand: Optional[str], firm_name: str, aliases: Optional[List[str]] = None) -> bool:
    """Spec v2.26: the same after normalisation, an alias, or every word of the
    shorter name (leaving out LLC, Inc, Co, Company, Houston, TX, and/&) is in
    the longer one."""
    if name_matches(cand, firm_name, aliases):
        return True
    a = _words(cand)
    for n in [firm_name] + list(aliases or []):
        b = _words(n)
        if not a or not b:
            continue
        short, long_ = (a, b) if len(a) <= len(b) else (b, a)
        if set(short) <= set(long_):
            return True
    return False


def _street(addr: Optional[str]) -> str:
    """Street part of an address, normalised: '4719 Strack Rd Suite E, Houston' -> '4719 strack rd'."""
    first = (addr or "").split(",")[0].lower()
    first = re.sub(r"\b(suite|ste|unit|#)\b.*$", "", first)
    first = re.sub(r"\b(road)\b", "rd", first)
    first = re.sub(r"\b(street)\b", "st", first)
    first = re.sub(r"\b(drive)\b", "dr", first)
    first = re.sub(r"\b(avenue)\b", "ave", first)
    first = re.sub(r"\b(boulevard)\b", "blvd", first)
    first = re.sub(r"[^a-z0-9 ]", " ", first)
    return " ".join(first.split())


def _city_of(addr: Optional[str]) -> str:
    parts = [p.strip() for p in (addr or "").split(",") if p.strip()]
    return parts[1].lower() if len(parts) >= 2 else ""


def address_matches(b: dict, firm_address: Optional[str], places: List[str]) -> bool:
    """Street address equal; or, where either has none, the listing's city is
    the firm's town or a place the firm names (Spec v2.26)."""
    f = _facts(b)
    ls, fs = _street(f.get("address")), _street(firm_address)
    if ls and fs and re.match(r"^\d", ls) and re.match(r"^\d", fs):
        return ls == fs
    city = (f.get("city") or "").strip().lower()
    return bool(city) and city in {p.strip().lower() for p in places if p}


def _accept(b: dict, by: str, calls: int, **kw) -> YelpRead:
    return YelpRead("found", found_by=by, business_id=b.get("id"), url=_link(b),
                    facts=_facts(b), calls=calls, **kw)


def settle(cands: List[dict], firm_name: str, aliases: List[str],
           firm_address: Optional[str], places: List[str]) -> tuple:
    """Spec v2.26 s.4 rule 3: one listing out of several, never review.
    Returns (listing, settled_by, other listings' links)."""
    if len(cands) == 1:
        return cands[0], "single", []
    named = [b for b in cands if name_matches(b.get("name"), firm_name, aliases)]
    if len(named) == 1:
        return named[0], "name", []
    pool = named or cands      # none named: the listing under the phone shows another name
    placed = [b for b in pool if address_matches(b, firm_address, places)]
    if not placed:
        # Spec v2.26 rule 3 (ii): street address, or failing that city.
        towns = {p.strip().lower() for p in places if p}
        placed = [b for b in pool if (_facts(b).get("city") or "").strip().lower() in towns]
    if len(placed) == 1:
        return placed[0], "address", []
    pool = placed or pool
    best = max(pool, key=lambda b: (b.get("review_count") or 0))
    return best, "duplicates", [_link(b) for b in pool if b is not best and _link(b)]


RETRY_WAIT_S = 5


def _sleep(s: float) -> None:
    import time
    time.sleep(s)


def _call(path: str, params: Dict[str, Any], key: str) -> tuple:
    """One request, retried once after RETRY_WAIT_S on a failure, 429 or 5xx (v2.26)."""
    status, data, reason = _request(path, params, key)
    if status is None or status == 429 or (status or 0) >= 500:
        _sleep(RETRY_WAIT_S)
        status, data, reason = _request(path, params, key)
        return status, data, reason, 2
    return status, data, reason, 1


def read_yelp_listing(firm_name: str, town: str, phone: Optional[str] = None,
                      state: str = "TX", key: Optional[str] = None,
                      address: Optional[str] = None, aliases: Optional[List[str]] = None,
                      places: Optional[List[str]] = None) -> YelpRead:
    """Spec v2.26 s.4 (Yelp matching without review): phone search, then a
    name and address search; several candidates settled by name, address,
    then as duplicates (most reviews). Closed listings are dropped. A call
    that fails twice is not_checked with a reason starting YELP-API-FAILED."""
    key = key or api_key()
    if not key:
        return YelpRead("not_checked", reason="YELP_API_KEY not set")
    aliases = [a for a in (aliases or []) if a]
    where = [town] + [p for p in (places or []) if p] + ([_city_of(address)] if _city_of(address) else [])
    calls = 0

    def failed(status, reason, data):
        return YelpRead("not_checked", reason="YELP-API-FAILED: " + _http_reason(status, reason, data),
                        calls=calls)

    def open_(bs):
        return [b for b in (bs or []) if not b.get("is_closed")]

    e164 = _e164(phone)
    if e164:
        status, data, reason, n = _call("/businesses/search/phone", {"phone": e164}, key)
        calls += n
        if status != 200 or not isinstance(data, dict):
            return failed(status, reason, data)
        hits = [b for b in open_(data.get("businesses")) if _same_phone(b.get("phone"), phone)]
        if hits:
            b, how, others = settle(hits, firm_name, aliases, address, where)
            return _accept(b, "phone", calls, candidates=len(hits), settled_by=how, others=others,
                           reason="%d open listing(s) under the firm's phone; settled by %s"
                           % (len(hits), how))
    status, data, reason, n = _call("/businesses/search", {
        "term": firm_name, "location": "%s, %s" % (town, state), "limit": 10}, key)
    calls += n
    if status != 200 or not isinstance(data, dict):
        return failed(status, reason, data)
    found = open_(data.get("businesses"))
    same_phone = [b for b in found if phone and _same_phone(b.get("phone"), phone)]
    if same_phone:
        b, how, others = settle(same_phone, firm_name, aliases, address, where)
        return _accept(b, "name_search", calls, candidates=len(same_phone), settled_by=how,
                       others=others, reason="found by name search with the firm's phone; settled by %s" % how)
    close = [b for b in found if name_close(b.get("name"), firm_name, aliases)
             and address_matches(b, address, where)]
    if close:
        b, how, others = settle(close, firm_name, aliases, address, where)
        differs = bool(phone)   # firm has a phone and this listing's is another (or none)
        return _accept(b, "name_address", calls, candidates=len(close), settled_by=how,
                       others=others, phone_differs=differs,
                       reason="found by name and address%s; settled by %s"
                       % ("; its phone is not the firm's" if differs else "", how))
    return YelpRead("not_found", reason="no open Yelp listing has the firm's phone, or a close name "
                    "and its address or city", calls=calls)
