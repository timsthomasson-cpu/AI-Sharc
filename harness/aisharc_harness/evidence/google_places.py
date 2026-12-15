"""Google Business Profile reader through the Google Places API (New) —
AI Sharc harness, Spec v2.14 s.4, s.6.1, s.6.3, s.13.

Route (Spec v2.14 s.4 'Google Business Profile — read route and storage'):
the listing is read through the Places API place details, found by the
firm's Google place ID. When no place ID is recorded for the firm, a Places
text search for "<name>, <town>, TX" finds one, and a result is accepted
ONLY when its phone or its normalised website matches the firm's (s.13
'Google place ID'): a name match alone never sets a place ID; several
matching results, or results that match on neither, go to the review queue.
A place ID already recorded is never overwritten (no text search is run).

Fields read (in memory only): name, phone, website, opening hours, primary
category, rating, rating count and business status. Reviews are not
requested (C1.3 does not read Google in this build).

STORAGE RULE (Spec s.4, s.14 exception): Google's terms allow the place ID
to be stored, not the listing content. The figures and wording returned by
Google live only on the GoogleRead object in memory, where the runner uses
them to decide each Item's result. What may be written to a file or the
database is exactly GoogleRead.stored(): the place ID, how the place ID was
found, the Google Maps link built from the place ID, checked_at, and the
per-Item result (which fields matched or differed). Never write
GoogleRead.facts anywhere.

When GOOGLE_PLACES_API_KEY is absent or a call fails, the read is
not_checked: the Items stay Not accessible (shown Not confirmed), as before
this reader existed. The key is sent in the X-Goog-Api-Key header, never in
a URL, and never logged or put in a reason.
"""

from __future__ import annotations

import os
import re
import urllib.parse
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..rules.engine import norm_phone, norm_text

API_KEY_ENV = "GOOGLE_PLACES_API_KEY"
PLACES_BASE = "https://places.googleapis.com/v1/places/"
SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
DETAILS_FIELDS = ",".join((
    "id", "displayName", "nationalPhoneNumber", "internationalPhoneNumber",
    "websiteUri", "regularOpeningHours", "primaryType",
    "primaryTypeDisplayName", "types", "rating", "userRatingCount",
    "businessStatus", "formattedAddress"))
SEARCH_FIELDS = ",".join("places." + f for f in (
    "id", "displayName", "formattedAddress", "nationalPhoneNumber",
    "internationalPhoneNumber", "websiteUri", "businessStatus"))
TIMEOUT_S = 30

BUSINESS_STATUS = {
    "OPERATIONAL": "open",
    "CLOSED_TEMPORARILY": "temporarily closed",
    "CLOSED_PERMANENTLY": "permanently closed",
}

# Hosts shared by many businesses: a website on one of them matches only
# on host + path, never on host alone.
_SHARED_HOSTS = ("facebook.com", "instagram.com", "yelp.com", "google.com",
                 "business.site", "linktr.ee", "nextdoor.com", "angi.com",
                 "homeadvisor.com", "thumbtack.com", "bbb.org", "wixsite.com",
                 "godaddysites.com", "square.site")


def api_key() -> Optional[str]:
    return os.environ.get(API_KEY_ENV) or None


def now_iso() -> str:
    """checked_at: ISO 8601 with seconds and offset, America/Chicago."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Chicago")).isoformat(timespec="seconds")
    except Exception:  # noqa: BLE001
        return datetime.now().astimezone().isoformat(timespec="seconds")


def maps_url(place_id: str) -> str:
    """The Google Maps link built from the place ID (stored)."""
    return "https://www.google.com/maps/place/?q=place_id:%s" % urllib.parse.quote(place_id, safe="")


def site_domain(norm: Optional[str]) -> Optional[str]:
    """The registrable part of a normalised website host for the place-ID
    match (Spec v2.20 s.13): the last two labels of the host, so that
    'houston.firm.com' and 'firm.com' compare equal. A shared host (Facebook,
    Yelp, a site builder) keeps its host + path, never its domain alone."""
    if not norm or "/" in norm:
        return norm
    if any(norm == h or norm.endswith("." + h) for h in _SHARED_HOSTS):
        return norm
    labels = norm.split(".")
    return ".".join(labels[-2:]) if len(labels) > 2 else norm


def phone_query(phone: Optional[str]) -> Optional[str]:
    """A US phone number written the way Google shows it, '(713) 555-0100',
    for the phone search (Spec v2.20 s.13); None if it is not ten digits."""
    n = norm_phone(phone or "")
    if not n or len(n) != 10 or not n.isdigit():
        return None
    return "(%s) %s-%s" % (n[:3], n[3:6], n[6:])


def norm_website(url: Optional[str]) -> Optional[str]:
    """Normalised website for the place-ID match: host without 'www.', and
    for a shared host (Facebook, Yelp, a site builder) host + path."""
    if not url:
        return None
    u = url.strip()
    if "://" not in u:
        u = "http://" + u
    p = urllib.parse.urlparse(u)
    host = (p.netloc or "").lower().split("@")[-1].split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return None
    if any(host == h or host.endswith("." + h) for h in _SHARED_HOSTS):
        path = (p.path or "").rstrip("/").lower()
        return host + path if path else None
    return host


def _request(method: str, url: str, headers: Dict[str, str],
             json_body: Optional[dict] = None) -> tuple:
    """One HTTPS call. Returns (status, parsed JSON or None, reason).
    Tests replace this function; no live call is made in tests."""
    import requests
    try:
        if method == "POST":
            r = requests.post(url, json=json_body, headers=headers, timeout=TIMEOUT_S)
        else:
            r = requests.get(url, headers=headers, timeout=TIMEOUT_S)
    except Exception as exc:  # noqa: BLE001
        # The exception class only: the message could echo request details.
        return None, None, "request failed (%s)" % type(exc).__name__
    try:
        data = r.json()
    except ValueError:
        data = None
    return r.status_code, data, ""


def _headers(key: str, fields: str) -> Dict[str, str]:
    return {"X-Goog-Api-Key": key, "X-Goog-FieldMask": fields,
            "Content-Type": "application/json"}


def _http_reason(status: Optional[int], reason: str) -> str:
    if status is None:
        return "Google Places API %s" % (reason or "request failed")
    return "Google Places API returned HTTP %d" % status


def text_search(query: str, key: str) -> tuple:
    """(ok, places, reason). places live in memory only."""
    status, data, reason = _request("POST", SEARCH_URL, _headers(key, SEARCH_FIELDS),
                                    {"textQuery": query, "maxResultCount": 5})
    if status != 200 or not isinstance(data, dict):
        return False, [], _http_reason(status, reason)
    return True, list(data.get("places") or []), ""


def place_details(place_id: str, key: str) -> tuple:
    """(ok, place, reason). The place lives in memory only."""
    url = PLACES_BASE + urllib.parse.quote(place_id, safe="")
    status, data, reason = _request("GET", url, _headers(key, DETAILS_FIELDS))
    if status == 404:
        return False, None, "Google Places API has no place for the place ID on record (HTTP 404)"
    if status != 200 or not isinstance(data, dict):
        return False, None, _http_reason(status, reason)
    return True, data, ""


def _place_phone(p: dict) -> Optional[str]:
    return norm_phone(p.get("nationalPhoneNumber") or p.get("internationalPhoneNumber") or "")


def _place_name(p: dict) -> Optional[str]:
    return (p.get("displayName") or {}).get("text")


def classify_candidates(places: List[dict], firm_name: str, town: str,
                        phones, websites) -> Dict[str, Any]:
    """Spec s.13 'Google place ID': accept a result only on a phone or
    normalised-website match. Returns {outcome, place_id, matched}:
      accepted          one result matches by phone or website, or (v2.21)
                        several match and exactly one matches by both
      several matches   more than one result matches, and not exactly one
                        by both phone and website (review queue)
      name only         a result has the firm's name (and town) but neither
                        phone nor website matches (review queue)
      no match          results returned, none matching name, phone or
                        website (review queue: Spec s.13 sends a result
                        whose name and phone both differ to the review queue)
      no results        the search returned nothing (no listing found)
    matched: the place IDs involved (IDs only — storable)."""
    if not places:
        return {"outcome": "no results", "place_id": None, "matched": [], "by": None}
    ref_phones = {norm_phone(p) for p in (phones or [])} - {None}
    ref_sites = {site_domain(norm_website(w)) for w in (websites or [])} - {None}
    hits = []
    for p in places:
        by = []
        if ref_phones and _place_phone(p) in ref_phones:
            by.append("phone")
        if ref_sites and site_domain(norm_website(p.get("websiteUri"))) in ref_sites:
            by.append("website")
        if by:
            hits.append((p, by))
    ids = list(dict.fromkeys(p.get("id") for p, _ in hits if p.get("id")))
    if len(ids) == 1:
        by = hits[0][1]
        return {"outcome": "accepted", "place_id": ids[0], "matched": ids,
                "by": " and ".join(by)}
    if len(ids) > 1:
        # Spec v2.21 s.13 (Tim, 2026-12-12): of several matching results,
        # accept the one result that matches on both phone and website.
        both = {}
        for p, by in hits:
            if p.get("id"):
                both.setdefault(p["id"], set()).update(by)
        full = [i for i in ids if both.get(i) == {"phone", "website"}]
        if len(full) == 1:
            return {"outcome": "accepted", "place_id": full[0], "matched": ids,
                    "by": "phone and website (tie-break over %d matches)" % len(ids)}
        return {"outcome": "several matches", "place_id": None, "matched": ids, "by": None}
    low_town = (town or "").lower()
    named = [p.get("id") for p in places
             if norm_text(_place_name(p)) == norm_text(firm_name)
             and (not low_town or low_town in (p.get("formattedAddress") or "").lower())]
    if named:
        return {"outcome": "name only", "place_id": None,
                "matched": [i for i in named if i], "by": None}
    return {"outcome": "no match", "place_id": None,
            "matched": [p.get("id") for p in places if p.get("id")], "by": None}


def _hours(place: dict) -> Dict[str, Any]:
    h = place.get("regularOpeningHours") or {}
    periods = h.get("periods") or []
    days = {(pd.get("open") or {}).get("day") for pd in periods} - {None}
    always_open = (len(periods) == 1 and not periods[0].get("close")
                   and (periods[0].get("open") or {}).get("hour", 0) == 0)
    return {"day_by_day": bool(periods) and (always_open or bool(days)),
            "open_24_7": always_open, "days_open": sorted(days),
            "weekday_descriptions": list(h.get("weekdayDescriptions") or [])}


class GoogleRead:
    """One firm's Google read. facts are in memory only (never stored);
    stored() is the only part that may be written anywhere."""

    def __init__(self, status: str, checked_at: str, reason: str = "",
                 search: str = "", place_id: Optional[str] = None,
                 place_id_source: Optional[str] = None,
                 facts: Optional[Dict[str, Any]] = None,
                 review_queue: Optional[Dict[str, Any]] = None,
                 candidates: Optional[List[dict]] = None):
        self.status = status            # found | absent | not_checked
        self.checked_at = checked_at
        self.reason = reason            # never contains Google content
        self.search = search
        self.place_id = place_id
        self.place_id_source = place_id_source
        self.facts = facts or {}        # IN MEMORY ONLY
        self.review_queue = review_queue
        self._candidates = candidates or []   # IN MEMORY ONLY
        self.item_results: Dict[str, Any] = {}
        self.field_results: Dict[str, str] = {}

    @property
    def found(self) -> bool:
        return self.status == "found"

    @property
    def maps_url(self) -> Optional[str]:
        return maps_url(self.place_id) if self.place_id else None

    @property
    def business_status(self) -> Optional[str]:
        """open / temporarily closed / permanently closed, or None."""
        return BUSINESS_STATUS.get(self.facts.get("business_status") or "")

    def ref(self) -> str:
        """Source reference for a row: place ID, Maps link, checked_at."""
        if self.found:
            return "Google place %s (%s; Places API, checked_at %s)" % (
                self.place_id, self.maps_url, self.checked_at)
        return "Google not confirmed: %s" % (self.reason or "not read")

    def stored(self) -> Dict[str, Any]:
        """Exactly what Spec s.4 lets the audit store for a Google listing."""
        return {
            "source": "Google Places API (place details)",
            "status": self.status,
            "place_id": self.place_id,
            "place_id_source": self.place_id_source,
            "maps_url": self.maps_url,
            "checked_at": self.checked_at,
            "reason": self.reason or None,
            "field_results": dict(self.field_results),
            "item_results": dict(self.item_results),
            "review_queue": self.review_queue,
            "attribution": "Google Maps",
            "storage_rule": "Spec v2.14 s.4: place ID, per-Item result, Maps "
                            "link and checked_at only; Google's wording and "
                            "figures are not stored",
        }


def _facts_from(place: dict) -> Dict[str, Any]:
    cats = []
    disp = (place.get("primaryTypeDisplayName") or {}).get("text")
    if disp:
        cats.append(disp)
    if place.get("primaryType"):
        cats.append(place["primaryType"].replace("_", " "))
    cats.extend(t.replace("_", " ") for t in (place.get("types") or [])
                if t not in ("point_of_interest", "establishment"))
    return {
        "name": _place_name(place),
        "phone": place.get("nationalPhoneNumber") or place.get("internationalPhoneNumber"),
        "website": place.get("websiteUri"),
        "address": place.get("formattedAddress"),
        "categories": list(dict.fromkeys(cats)),
        "rating": place.get("rating"),
        "count": place.get("userRatingCount"),
        "business_status": place.get("businessStatus"),
        "hours": _hours(place),
    }


def _not_checked(reason: str, search: str = "", **kw) -> GoogleRead:
    return GoogleRead("not_checked", now_iso(), reason=reason, search=search, **kw)


def read_google_listing(firm_name: str, town: str,
                        recorded_place_id: Optional[str] = None,
                        phones=None, websites=None,
                        key: Optional[str] = None, street: Optional[str] = None) -> GoogleRead:
    """Read the firm's Google listing. See the module docstring."""
    key = key or api_key()
    search = "Google Places text search: %s, %s, TX" % (firm_name, town)
    if not key:
        return _not_checked("%s is not set, so the Google Places API was not "
                            "called" % API_KEY_ENV, search,
                            place_id=recorded_place_id,
                            place_id_source="recorded" if recorded_place_id else None)
    if recorded_place_id:
        return _details(recorded_place_id, "recorded", key, search)
    ok, places, reason = text_search("%s, %s, TX" % (firm_name, town), key)
    if not ok:
        return _not_checked("%s; Google not checked" % reason, search)
    read = resolve(firm_name, town, places, phones, websites, key, search)
    read = _with_phone_search(read, firm_name, town, places, phones, websites, key)
    return _with_address_search(read, firm_name, town, street, phones, websites, key)


def _street_number(street: Optional[str]) -> Optional[str]:
    m = re.match(r"\s*(\d{2,6})\b", street or "")
    return m.group(1) if m else None


def _with_address_search(read: "GoogleRead", firm_name: str, town: str,
                         street: Optional[str], phones, websites,
                         key: Optional[str]) -> "GoogleRead":
    """Spec v2.25 s.4.3 rule 2 and s.13: when neither the name nor the phone
    searches find a single match, one more Places text search is made for
    the firm's name and street address (at most one call). Its results join
    the earlier ones under the same acceptance rule. A result that matches
    the firm's name and street number but not its phone or website is the
    GOOGLE-PHONE-DIFFERS case: the listing is the firm's and its phone or
    website differs. It does not set a place ID; it goes to the review queue
    with the listing found, and the G6.1 note says so (firm side)."""
    if (read.found or not key or not street or getattr(read, "_address_searched", False)
            or (read.review_queue or {}).get("reason") == "Google place ID: several matches"):
        return read
    q = "%s, %s, %s, TX" % (firm_name, street, town)
    ok, found, _reason = text_search(q, key)
    pool = list(read._candidates or [])
    seen = {p.get("id") for p in pool}
    for p in (found if ok else []):
        if p.get("id") not in seen:
            pool.append(p)
            seen.add(p.get("id"))
    search = read.search + "; address search: %s" % q
    if not pool:
        out = GoogleRead("absent", now_iso(), search=search,
                         reason="no results for any search (name and town, phone, name and "
                                "street address): no Google Business Profile found")
        out._address_searched = True
        return out
    out = resolve(firm_name, town, pool, phones, websites, key, search)
    out._phone_searched = getattr(read, "_phone_searched", set())
    out._address_searched = True
    if out.found:
        return out
    num = _street_number(street)
    same = [p for p in pool
            if norm_text(_place_name(p)) == norm_text(firm_name)
            and num and re.search(r"\b%s\b" % num, p.get("formattedAddress") or "")]
    if len(same) == 1 and same[0].get("id"):
        out = _not_checked(
            "a Google listing whose name and street address match the firm was found, but its "
            "phone and website differ from the firm's website (GOOGLE-PHONE-DIFFERS, Spec v2.25 "
            "s.4.3 rule 2b); the place ID is not set on this match and the listing goes to the "
            "review queue", search,
            review_queue={"reason": "Google place ID: name and address match, phone differs",
                          "candidate_place_ids": [same[0]["id"]]},
            candidates=pool)
        out._address_searched = True
    return out


MAX_PHONE_SEARCHES = 2


def _with_phone_search(read: "GoogleRead", firm_name: str, town: str,
                       places: List[dict], phones, websites,
                       key: Optional[str], searched=()) -> "GoogleRead":
    """Spec v2.20 s.13 (proposed): when the name-and-town search finds no
    single result matching the firm's phone or website — no result, no
    match, or a name-only match — the firm's phone numbers are searched
    too (at most MAX_PHONE_SEARCHES), and every result of both searches is
    classified together under the same acceptance rule (a phone or website
    match; several matches go to the review queue). Several matches from
    the name search are not searched further: they stay in the review
    queue."""
    if read.found or not key or (read.review_queue or {}).get("reason") == \
            "Google place ID: several matches":
        return read
    done = set(searched)
    queries = []
    for ph in phones or []:
        q = phone_query(ph)
        if q and q not in done and q not in queries:
            queries.append(q)
    queries = queries[:max(0, MAX_PHONE_SEARCHES - len(done))]
    if not queries:
        return read
    pool = list(places)
    seen = {p.get("id") for p in pool}
    for q in queries:
        ok, found, _reason = text_search(q, key)
        done.add(q)
        if not ok:
            continue
        for p in found:
            if p.get("id") not in seen:
                pool.append(p)
                seen.add(p.get("id"))
    search = read.search.split("; phone search")[0] + "; phone search: " + ", ".join(sorted(done))
    out = resolve(firm_name, town, pool, phones, websites, key, search)
    out._phone_searched = done
    return out


def resolve(firm_name: str, town: str, places: List[dict], phones, websites,
            key: Optional[str], search: str) -> GoogleRead:
    cls = classify_candidates(places, firm_name, town, phones, websites)
    if cls["outcome"] == "no results":
        return GoogleRead("absent", now_iso(), search=search,
                          reason="the Places text search returned no result")
    if cls["outcome"] != "accepted":
        return _not_checked(
            "Places text search found no single result matching the firm's "
            "phone or website (%s); a place ID is not set on a name match "
            "alone, and the result goes to the review queue (Spec s.13)"
            % cls["outcome"], search,
            review_queue={"reason": "Google place ID: %s" % cls["outcome"],
                          "candidate_place_ids": cls["matched"]},
            candidates=places)
    return _details(cls["place_id"], "text search: %s match" % cls["by"],
                    key, search)


def _details(place_id: str, source: str, key: Optional[str], search: str) -> GoogleRead:
    ok, place, reason = place_details(place_id, key) if key else (False, None, "no key")
    if not ok:
        return _not_checked("%s; Google not checked" % reason, search,
                            place_id=place_id, place_id_source=source)
    return GoogleRead("found", now_iso(), search=search, place_id=place_id,
                      place_id_source=source, facts=_facts_from(place))


def reresolve(read: GoogleRead, firm_name: str, town: str, phones, websites,
              street: Optional[str] = None) -> GoogleRead:
    """Re-classify a text search held in memory with more firm phones or
    websites (read from the website after the first classification). No new
    search is made; a place details call is made only on acceptance."""
    if read.found or read.place_id_source == "recorded":
        return read
    key = api_key()
    searched = getattr(read, "_phone_searched", set())
    if read._candidates:
        out = resolve(firm_name, town, read._candidates, phones, websites,
                      key, read.search)
        out._phone_searched = searched
    elif read.status == "absent":
        out = read
    else:
        return read   # not checked (API error or no key): nothing to re-classify
    out = _with_phone_search(out, firm_name, town, read._candidates, phones,
                             websites, key, searched)
    if getattr(read, "_address_searched", False):
        out._address_searched = True
    return _with_address_search(out, firm_name, town, street, phones, websites, key)


def sanitise(text: str, read: Optional[GoogleRead], keep=()) -> str:
    """Belt and braces: remove any Google value from a text before it is
    written. Used on notes and evidence when a Google read is in memory.
    `keep` holds texts the audit read from the firm's own sources (the
    URLs of the website pages it fetched). A Google value inside one of
    them is the firm's own data, not a Google value, so it is left as it is
    (2026-12-01: a page URL that began with the website Google lists was
    cut to "[Google value not stored]service-area/...")."""
    if not text or not read or not read.facts:
        return text
    f = read.facts
    out = text
    held = {}
    for i, k in enumerate(sorted({k for k in keep if k}, key=len, reverse=True)):
        if k in out:
            token = "\x00KEEP%d\x00" % i
            held[token] = k
            out = out.replace(k, token)
    for val in (f.get("name"), f.get("phone"), f.get("address"), f.get("website")):
        if val and len(str(val)) >= 4 and str(val) in out:
            out = out.replace(str(val), "[Google value not stored]")
    for d in (f.get("hours") or {}).get("weekday_descriptions") or []:
        if d and d in out:
            out = out.replace(d, "[Google value not stored]")
    for token, k in held.items():
        out = out.replace(token, k)
    return out
