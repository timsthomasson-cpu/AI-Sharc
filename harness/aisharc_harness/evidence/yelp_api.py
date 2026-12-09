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

Statuses: found / not_found / review / not_checked (no key, or a call failed).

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
    status: str                       # found / not_found / review / not_checked
    reason: str = ""
    found_by: str = ""                # phone / name_search
    business_id: Optional[str] = None
    url: Optional[str] = None
    facts: Dict[str, Any] = field(default_factory=dict)   # in memory only
    candidates: int = 0
    calls: int = 0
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
            "is_closed": b.get("is_closed"), "city": loc.get("city"), "zip": loc.get("zip_code")}


def _accept(b: dict, by: str, calls: int) -> YelpRead:
    url = (b.get("url") or "").split("?")[0] or None
    return YelpRead("found", found_by=by, business_id=b.get("id"), url=url,
                    facts=_facts(b), candidates=1, calls=calls)


def read_yelp_listing(firm_name: str, town: str, phone: Optional[str] = None,
                      state: str = "TX", key: Optional[str] = None) -> YelpRead:
    key = key or api_key()
    if not key:
        return YelpRead("not_checked", reason="YELP_API_KEY not set")
    calls = 0
    e164 = _e164(phone)
    if e164:
        status, data, reason = _request("/businesses/search/phone", {"phone": e164}, key)
        calls += 1
        if status != 200 or not isinstance(data, dict):
            return YelpRead("not_checked", reason=_http_reason(status, reason, data), calls=calls)
        hits = [b for b in (data.get("businesses") or []) if _same_phone(b.get("phone"), phone)]
        if len(hits) == 1:
            return _accept(hits[0], "phone", calls)
        if len(hits) > 1:
            return YelpRead("review", reason="%d Yelp listings share the firm's phone" % len(hits),
                            candidates=len(hits), calls=calls)
    status, data, reason = _request("/businesses/search", {
        "term": firm_name, "location": "%s, %s" % (town, state), "limit": 10}, key)
    calls += 1
    if status != 200 or not isinstance(data, dict):
        return YelpRead("not_checked", reason=_http_reason(status, reason, data), calls=calls)
    want = norm_text(firm_name or "")
    hits: List[dict] = []
    for b in data.get("businesses") or []:
        if phone and b.get("phone"):
            if _same_phone(b.get("phone"), phone):
                hits.append(b)
        elif want and norm_text(b.get("name") or "") == want:
            hits.append(b)
    if len(hits) == 1:
        return _accept(hits[0], "name_search", calls)
    if len(hits) > 1:
        return YelpRead("review", reason="%d Yelp listings match the firm" % len(hits),
                        candidates=len(hits), calls=calls)
    return YelpRead("not_found", reason="no Yelp listing matches the firm's phone or exact name", calls=calls)
