"""Evidence for the v2.25 area and location Items (Spec v2.25 s.6.11).

C2.5 searched town named, C2.6 11 or more places within 25 miles named, C2.7 a ZIP within 10 miles named
and C2.8 firm located within 10 miles are decided from the place record (area_extract.extract, Spec v2.24
s.13) and the firm list. Distances are worked out at audit time from the ZIP centres in tx_zips; a place's
distance is the distance of its nearest ZIP (tx_place_names), as in the 15 Dec 2026 Item analysis the
points were set from. Counties are not counted.
"""

from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, List, Optional

_GEO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tx_geo.json")
_CACHE: Dict[str, Any] = {}


def _geo() -> Dict[str, Any]:
    if not _CACHE:
        with open(_GEO, encoding="utf-8") as fh:
            _CACHE.update(json.load(fh))
    return _CACHE


def miles_between_zips(a: str, b: str) -> Optional[float]:
    z = _geo()["zips"]
    if a not in z or b not in z:
        return None
    (la1, lo1), (la2, lo2) = z[a], z[b]
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def place_miles(norm: str, zip_code: str) -> Optional[float]:
    best = None
    for z in _geo()["places"].get(norm) or []:
        d = miles_between_zips(z, zip_code)
        if d is not None and (best is None or d < best):
            best = d
    return best


def area_item_evidence(place_rec: Optional[Dict[str, Any]], town: str, zip_code: str,
                       firm_zip: Optional[str], firm_zip_source: str = "firm list",
                       place_miles_max: float = 25, zip_miles_max: float = 10) -> Dict[str, Dict[str, Any]]:
    """Evidence dicts for C2.5, C2.6, C2.7 and C2.8 (rules/engine.py)."""
    rec = place_rec or {}
    has_data = rec.get("sa_places") is not None
    reason = (rec.get("note") or "no place data").replace("no place data: ", "")
    town_norm = (town or "").strip().lower()
    town_zips = set(_geo()["places"].get(town_norm) or [])
    places = rec.get("sa_places") or []
    norms = {p.get("norm") for p in places if p.get("norm")}
    town_named = town_norm in norms or any(
        set(_geo()["places"].get(n) or []) & town_zips and n != town_norm
        and any(p.get("norm") == n and "alias" in (p.get("kinds") or []) for p in places)
        for n in norms)
    nearby = []
    for n in sorted(norms):
        if n == town_norm:
            continue
        d = place_miles(n, zip_code)
        if d is not None and d <= place_miles_max:
            nearby.append(n)
    zips = []
    for z in rec.get("sa_zips_explicit") or []:
        d = miles_between_zips(z, zip_code)
        if z == zip_code or (d is not None and d <= zip_miles_max):
            zips.append(z)
    base = {"place_data": has_data, "reason": reason, "searched_zip": zip_code, "town": town}
    if not firm_zip and rec.get("address_zip"):
        firm_zip, firm_zip_source = rec["address_zip"], "address on the website"
    miles = miles_between_zips(firm_zip, zip_code) if firm_zip else None
    return {
        "C2.5": dict(base, town_named=bool(town_named)),
        "C2.6": dict(base, nearby_places=nearby),
        "C2.7": dict(base, nearby_zips=sorted(set(zips))),
        "C2.8": {"firm_zip": firm_zip if miles is not None else None, "miles": miles,
                 "source": firm_zip_source},
    }
