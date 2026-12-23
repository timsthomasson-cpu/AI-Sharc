"""Directory and shared hosts, and directory-listing records (Spec v2.30, §4.1.1, §5, §13).

A URL on one of these hosts (or a sub-domain of one) is never a firm's own website: it is a directory,
review, lead, search, map or social page, or a site builder's shared domain. Tim's check of 70 Houston
firms on 19 Dec 2026 found the first six. Add a new directory here with a line in the Specification's
change log.

A firm record is a directory listing (not a firm) when, after the website search, it has no own website
and no Google listing, and its name is generic (every word a trade, service, place or marketing word)
or every phone it has is held by another firm with a different name.
"""
from __future__ import annotations

import re
import urllib.parse
from typing import Iterable, Optional

from .engine import norm_text

DIRECTORY_HOSTS = (
    # Tim's check, 19 Dec 2026
    "hvacservice.io", "bizapedia.com", "centralacsystemguide.com", "ductwood.com",
    "chamberofcommerce.com", "networx.com",
    "besthvacrepairservicesnearme.net",   # a lead page recorded as Houston AC & Heating Services' website
    # contractor directory pages accepted by mistake in the OpenAI test (v2.31) and the Google-listing test (v2.33)
    "pros411.com", "curbwaste.com", "nears.me", "contractorsestimates.com",
    "usmapid.org", "usmapinformation.com", "all.biz",
    "ciwebgroup.com",                     # web designer's development copies (Rice Brothers, v2.31)
    # review, lead and directory sites
    "yelp.com", "yellowpages.com", "bbb.org", "angi.com", "angieslist.com", "homeadvisor.com",
    "thumbtack.com", "porch.com", "houzz.com", "buildzoom.com", "manta.com", "mapquest.com",
    "nextdoor.com", "birdeye.com", "superpages.com", "expertise.com", "threebestrated.com",
    "opencorporates.com", "dnb.com", "zoominfo.com", "bloomberg.com", "indeed.com", "glassdoor.com",
    "local.com", "merchantcircle.com", "cylex.us.com", "hotfrog.com", "brownbook.net", "n49.com",
    "showmelocal.com", "chamberofcommerce.org", "alignable.com", "trustpilot.com", "find-us-here.com",
    "ezlocal.com", "citysquares.com", "yellowbook.com", "dexknows.com", "callupcontact.com",
    # search engines and maps
    "google.com", "bing.com", "yahoo.com", "duckduckgo.com", "apple.com", "maps.app.goo.gl", "goo.gl",
    # social networks and video
    "facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com", "tiktok.com",
    "youtube.com", "pinterest.com", "reddit.com",
    # site builders' shared domains and link pages (used with their path only, never as a firm's domain)
    "business.site", "wixsite.com", "godaddysites.com", "square.site", "canva.site", "linktr.ee",
)


def host_of(url: Optional[str]) -> str:
    if not url:
        return ""
    u = url.strip()
    if "://" not in u:
        u = "http://" + u
    host = (urllib.parse.urlsplit(u).netloc or "").lower().split("@")[-1].split(":")[0]
    return host[4:] if host.startswith("www.") else host


def is_directory_url(url: Optional[str]) -> bool:
    """True when the URL is on a directory or shared host (or a sub-domain of one), so it is not a firm's
    own website (Spec v2.30 change 2)."""
    host = host_of(url)
    return bool(host) and (any(host == h or host.endswith("." + h) for h in DIRECTORY_HOSTS) or is_dev_host(host))


_DEV_LABEL = re.compile(r"^(?:dev|staging|test|preview)$|-(?:dev|staging)$")


def is_dev_host(host: str) -> bool:
    """A development or preview copy of a site (Spec v2.31 change 3): a host of three or more labels whose
    first label is dev, staging, test or preview, or ends in -dev or -staging."""
    labels = (host or "").split(".")
    return len(labels) >= 3 and bool(_DEV_LABEL.search(labels[0]))


TRADE_WORDS = {
    "air", "conditioning", "conditioner", "conditioners", "ac", "airconditioning", "heating", "heat", "cooling",
    "hvac", "duct", "ducts", "repair", "repairs", "service", "services", "installation", "installations",
    "install", "maintenance", "contractor", "contractors", "mechanical", "company", "co", "inc", "llc",
    "and", "of", "the", "a", "c", "systems", "system", "replacement", "furnace", "unit", "units",
}
# The towns AI Sharc runs shopping queries in, and their metro cities, as single words: like "houston", they say
# where a firm works, not which firm it is (Tim 2026-12-23, "fix Houston only rules").
AREA_WORDS = {"houston", "plano", "dallas", "fort", "worth", "san", "antonio", "brenham", "nacogdoches"}
PLACE_WORDS = AREA_WORDS | {"tx", "texas", "city", "downtown", "midtown"}
MARKETING_WORDS = {"best", "top", "local", "pro", "pros", "expert", "experts", "emergency", "24", "7", "247",
                   "near", "me", "directory", "listing", "affordable", "cheap", "quality", "reliable"}


def name_words(name: Optional[str]) -> list:
    n = norm_text(name or "")
    n = re.sub(r"[-–—|]", " ", n)
    return [w for w in n.split() if w]


def is_generic_name(name: Optional[str], town: Optional[str] = None) -> bool:
    """Every word of the normalised name is a trade, service, place or marketing word (Spec v2.30
    change 3a). The firm's own town counts as a place word."""
    words = name_words(name)
    if not words:
        return False
    places = set(PLACE_WORDS)
    places.update(name_words(town))
    allowed = TRADE_WORDS | places | MARKETING_WORDS
    return all(w in allowed for w in words)


def shared_lead_number(phones: Iterable[str], holders: dict, own_norm_name: str) -> bool:
    """Spec v2.30 change 3b: every phone the firm has is also held by another firm whose normalised
    name differs. holders maps a phone (10 digits) to the normalised names of the OTHER firms holding it."""
    phones = [p for p in phones if p]
    if not phones:
        return False
    return all(any(n != own_norm_name for n in holders.get(p, ())) for p in phones)
