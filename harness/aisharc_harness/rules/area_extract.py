"""Places named on the firm's website (Spec v2.24 s.13).

From the pages an audit reads, record the Texas places, counties and ZIPs the website names as its
service area, the firm's own address apart from them, and the region wording (Greater Houston and the
like). Nothing here is scored: the record feeds reports and the rubric tests until Tim decides the
town and area rule.

A place counts only when it is a whole-word match to a name in the Texas place list (tx_places.json,
from public.tx_place_names) AND one of these holds, so a person's name, a brand or an ordinary word
that happens to be a town is not counted:

  json-ld            areaServed in the page's structured data
  url slug           a same-site page address whose last part is the place (for example
                     /areas-we-serve/katy-tx or /ac-repair-sugar-land)
  with TX            the place is followed by ", TX" or ", Texas"
  list               the place is one of three or more places in a row, separated by commas,
                     bullets, line breaks or "and"
  service wording    the place follows service-area wording (serving, we serve, service area ...)
  area page line     on a service-area page, a line or link that is the place alone

In the page text a match must be written with capitals (Katy, KATY), never all lower case.

ZIPs count only when they are Texas ZIPs (tx_zips) in a list of three or more ZIPs, after
service-area or "ZIP code" wording, or in areaServed; never inside a phone number, a street
address or a price.

Distances are not worked out here: reports do that for the ZIP searched (Spec v2.24 s.13).
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
from typing import Any, Dict, Iterable, List, Optional

EXTRACTOR_VERSION = "area-v2.24.2"

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tx_places.json")
_LIST = None


def _load():
    global _LIST
    if _LIST is None:
        with open(_DATA, encoding="utf-8") as fh:
            d = json.load(fh)
        _LIST = {"places": d["places"], "counties": set(d["counties"]), "zips": set(d["zips"])}
        names = sorted(d["places"], key=len, reverse=True)
        _LIST["place_re"] = re.compile(
            r"(?<![A-Za-z0-9])(" + "|".join(_pattern(n) for n in names) + r")(?![A-Za-z0-9])", re.I)
    return _LIST


def _pattern(norm: str) -> str:
    # 'sugar land' matches 'Sugar Land', 'Sugar-Land' and 'Sugarland' is a different name;
    # 'ft worth' matches 'Ft. Worth'.
    return r"[\s\-]+".join(re.escape(w) + (r"\.?" if len(w) <= 3 else "") for w in norm.split())


def norm(text: str) -> str:
    t = (text or "").lower().replace("&", " and ")
    t = re.sub(r"[.'’]", "", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# ---------------------------------------------------------------------------
# Wording
# ---------------------------------------------------------------------------

SERVICE_WORDING = re.compile(
    r"\b(serving|we serve|we service|proudly serv\w*|service areas?|areas? we serve|areas? served|"
    r"areas? we service|cities we serve|communities we serve|serves|serviced|locations we serve|"
    r"service throughout|providing service (?:to|in)|available in|throughout)\b", re.I)
ZIP_WORDING = re.compile(r"\bzip\s*codes?\b|\bzips?\b|\bpostal codes?\b", re.I)
REGION_WORDING = re.compile(
    r"\b([Gg]reater [A-Z][a-z]+(?: [A-Z][a-z]+)?(?: area)?|[A-Z][a-z]+ (?:metro(?:politan)? )?area|"
    r"inner loop|outer loop|surrounding (?:areas|communities|cities|counties)|and surrounding\b[^.\n]{0,30}|"
    r"nearby (?:areas|cities|communities)|and more)\b")
UNNAMED_EXTRA = re.compile(r"surrounding|nearby|and more|beyond|and other", re.I)

SEPARATOR = re.compile(r"^(?:\s*(?:,|;|\||/|•|·|–|—|-|\*|and|&|or|the|\n)\s*)+$|^\s+$", re.I)
TX_AFTER = re.compile(r"^,?\s*(?:TX|Tex\.?|Texas)\b")

PHONE = re.compile(r"\(?\b\d{3}\)?[\s.\-]\d{3}[\s.\-]\d{4}\b")
ADDRESS = re.compile(
    r"\b(\d{1,6}\s+[A-Za-z0-9 .#'\-]{2,60}?),?\s*(?:(?:Suite|Ste\.?|Unit|#)\s*[\w\-]+,?\s*)?"
    r"([A-Z][A-Za-z .'\-]{2,30}?),?\s*(?:TX|Texas)\.?,?\s*(7[5-9]\d{3})(?:-\d{4})?\b")
ZIP = re.compile(r"(?<![\d$#\-.])\b(7[5-9]\d{3})\b(?!-\d{3})(?![\d.,]\d)")

SLUG_DROP = {"ac", "a", "c", "hvac", "air", "conditioning", "conditioner", "repair", "repairs", "heating",
             "cooling", "plumbing", "plumber", "plumbers", "electrician", "electricians", "electrical",
             "electric", "roofing", "roofer", "roof", "installation", "install", "replacement", "service",
             "services", "company", "contractor", "contractors", "near", "me", "in", "best", "the", "of",
             "emergency", "furnace", "heater", "water", "tx", "texas", "and", "area", "location", "city"}
AREA_PARENTS = ("area", "areas", "service-area", "service-areas", "areas-we-serve", "areas-served",
                "locations", "location", "cities", "city", "communities", "serving", "where-we-serve",
                "service-locations", "near-me", "areas-we-service")

LINK = re.compile(r'<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', re.I | re.S)
JSONLD = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.I | re.S)
TAGS = re.compile(r"<[^>]+>")

# Towns whose names are ordinary words (or are written that way in HVAC text). In the page text they
# count only with ", TX"; structured data and page addresses still count (first check, 14 Dec 2026:
# "Call", "Best", "West", "Post", "Center", "Rice", "Cool", "Comfort" were picked up as towns).
COMMON_WORDS = {
    "call", "best", "west", "east", "north", "south", "post", "center", "centre", "rice", "cool", "comfort",
    "ridge", "loop", "forest", "meadow", "quail", "shepherd", "energy", "commerce", "garden", "point", "star",
    "union", "liberty", "sunset", "paradise", "mission", "ranger", "tool", "pride", "hope", "joy", "gay",
    "early", "plains", "valley", "lake", "river", "springs", "city", "village", "fairfield", "nada", "cost",
    "price",
    "gas", "carbon", "mercury", "venus", "earth", "kingsland", "industry", "progress", "telephone", "ace",
    "blue", "white", "golden", "silver", "royal", "victory", "pilot", "service", "premier", "elite",
}
# Words that may sit next to a place without making it part of a longer name ("Katy AC Repair",
# "Serving Katy", "In Katy").
NEXT_OK = {"tx", "texas", "area", "areas", "county", "neighborhood", "neighborhoods", "and", "or", "&"}
PREV_OK = {"serving", "serve", "serves", "service", "in", "near", "and", "of", "to", "the", "for", "around",
           "throughout", "from", "across", "&", "or", "including", "covering", "proudly", "areas", "area",
           "cities", "communities", "locations", "neighborhoods", "zip", "codes"}


def _part_of_longer_name(text: str, m, starts=frozenset(), ends=frozenset()) -> bool:
    """True when a match sits inside a longer capitalised name that is not in the place list:
    "West" in "West University", "Washington" in "Washington Avenue", "Kirby" in "Upper Kirby".
    A neighbouring word that is itself the start or end of a place ("Bellaire West University Place",
    menus joined by spaces) does not count as part of a longer name."""
    nxt = re.match(r"[ \t]+([A-Za-z][\w'&.-]*)", text[m.end():m.end() + 40])
    if nxt and m.end() + nxt.start(1) in starts:
        nxt = None
    if nxt:
        w = nxt.group(1)
        if w[0].isupper() and w.lower().strip(".") not in NEXT_OK | SLUG_DROP:
            return True
    window_start = max(0, m.start() - 40)
    prv = re.search(r"([A-Za-z][\w'&.-]*)[ \t]+$", text[window_start:m.start()])
    if prv and window_start + prv.end(1) in ends:
        prv = None
    if prv:
        w = prv.group(1)
        if w[0].isupper() and w.lower().strip(".") not in PREV_OK | SLUG_DROP:
            return True
    return False


HOW_ORDER = ["json-ld", "url slug", "with TX", "list", "service wording", "area page line"]


# ---------------------------------------------------------------------------
# Parts
# ---------------------------------------------------------------------------

def _is_capitalised(s: str) -> bool:
    words = [w for w in re.split(r"[\s\-]+", s) if w]
    return bool(words) and all(w[0].isupper() for w in words if w[0].isalpha())


def _json_objects(html: str) -> Iterable[Any]:
    for block in JSONLD.findall(html or ""):
        try:
            data = json.loads(block.strip())
        except (ValueError, TypeError):
            continue
        stack = [data]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                yield x
                stack.extend(v for v in x.values() if isinstance(v, (dict, list)))
            elif isinstance(x, list):
                stack.extend(x)


def _area_served_values(obj: Dict[str, Any]) -> List[str]:
    v = obj.get("areaServed")
    out: List[str] = []
    for x in (v if isinstance(v, list) else [v]):
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, dict):
            for key in ("name", "addressLocality", "postalCode"):
                if isinstance(x.get(key), str):
                    out.append(x[key])
    return out


def _match_value(value: str, L) -> Dict[str, List[str]]:
    """A structured-data value: the whole value, or each comma part, as a place, county or ZIP."""
    found = {"places": [], "counties": [], "zips": []}
    for part in re.split(r"[,;|/]| and ", value):
        p = norm(re.sub(r"\b(?:tx|texas)\b\.?", "", part, flags=re.I))
        if not p:
            continue
        if p in L["zips"]:
            found["zips"].append(p)
        elif p.endswith(" county") and p[:-7] in L["counties"]:
            found["counties"].append(p[:-7])
        elif p in L["places"]:
            found["places"].append(p)
    for z in ZIP.findall(value):
        if z in L["zips"] and z not in found["zips"]:
            found["zips"].append(z)
    return found


def _slug_place(url: str, host: str, L) -> Optional[str]:
    u = urllib.parse.urlparse(url)
    if host and u.netloc and u.netloc.lower() != host:
        return None
    parts = [p for p in u.path.lower().split("/") if p]
    if not parts:
        return None
    last = re.sub(r"\.(html?|php|aspx?)$", "", parts[-1])
    tokens = [t for t in re.split(r"[-_]+", last) if t]
    kept = [t for t in tokens if t not in SLUG_DROP]
    if not kept or len(kept) > 4:
        return None
    cand = " ".join(kept)
    if cand not in L["places"]:
        return None
    dropped = len(kept) < len(tokens)
    parent = parts[-2] if len(parts) > 1 else ""
    if dropped or parent in AREA_PARENTS or any(w in parent for w in ("area", "location", "serv")):
        return cand
    return None


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def extract(pages: List[Dict[str, Any]], pages_failed: int = 0, home_url: str = "") -> Dict[str, Any]:
    """pages: [{"url", "text", "html" (optional), "role"}] — role is home, service, contact, warranty or
    area. Returns the place record (Spec v2.24 s.13)."""
    L = _load()
    host = urllib.parse.urlparse(home_url or (pages[0]["url"] if pages else "")).netloc.lower()
    places: Dict[str, Dict[str, Any]] = {}
    counties: List[str] = []
    zips: List[str] = []
    addresses: List[Dict[str, Any]] = []
    region: List[str] = []
    unnamed_extra = False
    per_page: Dict[str, int] = {}

    def add_place(n: str, written: str, how: str, url: str):
        if n not in L["places"]:
            return
        cur = places.get(n)
        if cur is None:
            places[n] = {"name": written.strip(), "norm": n, "kinds": L["places"][n], "how": how, "url": url}
            per_page[url] = per_page.get(url, 0) + 1
        elif HOW_ORDER.index(how) < HOW_ORDER.index(cur["how"]):
            cur.update(how=how, url=url)

    def add_zip(z: str):
        if z in L["zips"] and z not in zips:
            zips.append(z)

    def add_county(c: str):
        if c in L["counties"] and c not in counties:
            counties.append(c)

    for pg in pages:
        url, html, role = pg.get("url") or "", pg.get("html") or "", pg.get("role") or ""
        text = pg.get("text") or (TAGS.sub(" ", html) if html else "")

        # Structured data: areaServed and the firm's address.
        for obj in _json_objects(html):
            for value in _area_served_values(obj):
                f = _match_value(value, L)
                for p in f["places"]:
                    add_place(p, value if norm(value) == p else p.title(), "json-ld", url)
                for c in f["counties"]:
                    add_county(c)
                for z in f["zips"]:
                    add_zip(z)
            addr = obj.get("address")
            for a in (addr if isinstance(addr, list) else [addr]):
                if isinstance(a, dict) and (a.get("addressLocality") or a.get("postalCode")):
                    rec = {"street": a.get("streetAddress"), "city": a.get("addressLocality"),
                           "zip": (str(a.get("postalCode") or "")[:5] or None), "source": "json-ld", "url": url}
                    if rec not in addresses:
                        addresses.append(rec)

        # Page addresses: this page's own and every same-site link.
        hrefs = [url]
        for h, _ in LINK.findall(html):
            try:
                hrefs.append(urllib.parse.urljoin(url, h.strip()))
            except ValueError:  # a malformed link (for example http://[placeholder]/) is skipped
                continue
        for h in hrefs:
            try:
                p = _slug_place(h, host, L)
            except ValueError:
                continue
            if p:
                add_place(p, p.title(), "url slug", h.split("?")[0])

        # Street addresses: recorded apart, then blanked so they do not count as service area.
        def _addr(m):
            rec = {"street": m.group(1).strip(), "city": m.group(2).strip(), "zip": m.group(3),
                   "source": "page text", "url": url}
            if not any(a.get("zip") == rec["zip"] and norm(a.get("city") or "") == norm(rec["city"])
                       for a in addresses):
                addresses.append(rec)
            return " " * len(m.group(0))
        text = ADDRESS.sub(_addr, text)
        text = PHONE.sub(lambda m: " " * len(m.group(0)), text)

        # Region wording.
        for m in REGION_WORDING.finditer(text):
            w = re.sub(r"\s+", " ", m.group(0)).strip()
            if w.lower() not in (r.lower() for r in region):
                region.append(w)
        # A region alone is not the town (Spec v2.15 s.6.2): "Greater Houston" does not name Houston.
        # A neighbourhood named "Greater ..." in the place list (Greater Heights) is a place, not a region.
        text = re.sub(r"\b[Gg]reater [A-Z][a-z]+(?: [A-Z][a-z]+)?\b",
                      lambda m: m.group(0) if norm(m.group(0)) in L["places"] else " " * len(m.group(0)), text)
        if UNNAMED_EXTRA.search(text) and SERVICE_WORDING.search(text):
            unnamed_extra = True

        # Counties written as "<Name> County".
        for m in re.finditer(r"\b([A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+)?) Count(?:y|ies)\b", text):
            add_county(norm(m.group(1)))

        # Place names in the text.
        caps = [m for m in L["place_re"].finditer(text) if _is_capitalised(m.group(0))]
        starts, ends = {m.start() for m in caps}, {m.end() for m in caps}
        matches = [m for m in caps if not _part_of_longer_name(text, m, starts, ends)]
        svc_ends = [m.end() for m in SERVICE_WORDING.finditer(text)]
        in_list = set()
        run = [0] if matches else []
        for i in range(1, len(matches) + 1):
            if i < len(matches) and SEPARATOR.match(_between(text, matches[i - 1], matches[i], tx=True)):
                run.append(i)
                continue
            if len(run) >= 3:
                in_list.update(run)
            run = [i]
        for i, m in enumerate(matches):
            n = norm(m.group(0))
            after = text[m.end():m.end() + 12]
            if TX_AFTER.match(after):
                add_place(n, m.group(0), "with TX", url)
            elif n in COMMON_WORDS:
                continue
            elif i in in_list:
                add_place(n, m.group(0), "list", url)
            elif any(0 <= m.start() - e <= 40 and "." not in text[e:m.start()] and "\n" not in text[e:m.start()]
                     for e in svc_ends):
                add_place(n, m.group(0), "service wording", url)
            elif role == "area":
                line_start = text.rfind("\n", 0, m.start()) + 1
                line_end = text.find("\n", m.end())
                line = text[line_start:line_end if line_end >= 0 else len(text)]
                if norm(re.sub(r",?\s*(?:TX|Texas)\b\.?", "", line)) == n:
                    add_place(n, m.group(0), "area page line", url)

        # ZIPs.
        zm = [m for m in ZIP.finditer(text) if m.group(1) in L["zips"]]
        zip_list = set()
        run = [0] if zm else []
        for i in range(1, len(zm) + 1):
            if i < len(zm) and SEPARATOR.match(text[zm[i - 1].end():zm[i].start()] or " "):
                run.append(i)
                continue
            if len(run) >= 3:
                zip_list.update(run)
            run = [i]
        zip_words = [m.end() for m in ZIP_WORDING.finditer(text)]
        for i, m in enumerate(zm):
            if (i in zip_list
                    or any(0 <= m.start() - e <= 60 for e in svc_ends)
                    or any(0 <= m.start() - e <= 150 for e in zip_words)):
                add_zip(m.group(1))

    main_addr = addresses[0] if addresses else {}
    source = max(per_page, key=per_page.get) if per_page else None
    return {
        "extractor_version": EXTRACTOR_VERSION,
        "pages_read": len(pages),
        "pages_failed": pages_failed,
        "sa_places": sorted(places.values(), key=lambda p: p["norm"]),
        "sa_counties": counties,
        "sa_zips_explicit": zips,
        "sa_unnamed_extra": unnamed_extra,
        "sa_unnamed_wording": "; ".join(region[:8]) or None,
        "sa_source_url": source,
        "address_street": main_addr.get("street"),
        "address_city": main_addr.get("city"),
        "address_zip": main_addr.get("zip"),
        "address_source": main_addr.get("source"),
        "address_url": main_addr.get("url"),
        "addresses": addresses,
        "page_urls": [p.get("url") for p in pages],
    }


def _between(text: str, a, b, tx: bool = False) -> str:
    s = text[a.end():b.start()]
    if tx:
        s = re.sub(r"^,?\s*(?:TX|Texas)\b\.?", "", s)
    return s or " "


def pages_from_audit(p: Dict[str, Any]) -> tuple:
    """The pages fetch_firm_pages() read, in the form extract() takes, and how many linked pages failed."""
    out, seen = [], set()

    def add(url, text, html, role):
        if not url or url.rstrip("/") in seen or not (text or html):
            return
        seen.add(url.rstrip("/"))
        out.append({"url": url, "text": text or "", "html": html or "", "role": role})

    add(p.get("home_url"), p.get("home_text"), p.get("home_html"), "home")
    add(p.get("service_url"), p.get("service_text"), p.get("service_html"), "service")
    for ap in p.get("area_pages") or []:
        add(ap.get("url"), ap.get("text"), ap.get("html"), "area")
    add(p.get("contact_url"), p.get("contact_text"), None, "contact")
    add(p.get("warranty_url"), p.get("warranty_text"), None, "warranty")
    failed = sum(1 for k in ("service_url", "contact_url", "warranty_url")
                 if p.get(k) and p[k].rstrip("/") not in seen)
    return out, failed + int(p.get("area_pages_failed") or 0)
