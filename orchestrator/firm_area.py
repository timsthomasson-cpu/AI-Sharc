#!/usr/bin/env python3
"""The area a firm belongs to: which ZIPs count as "near the firm" when a website or Google listing matches by name.

Until 23 Dec 2026 the firm lookup and the website search accepted a name match only with a Houston-area ZIP
(770xx-775xx), whatever town the firm was in. Tim, 2026-12-23: "fix Houston only rules".

A ZIP is in the firm's area when it is within RADIUS_MILES of the firm's own ZIP, address or town (public.tx_zips);
a record with none of these takes the town and ZIP of the shopping query that named it. For a Houston-area firm
770xx-775xx still counts as before. A record with no place at all is treated as a Houston record, as before.
"""
import math
import re

RADIUS_MILES = 50
HOUSTON = re.compile(r"^77[0-5]\d\d$")
ZIP = re.compile(r"\b(7\d{4})\b")


class Area:
    def __init__(self, near=(), houston=False):
        self.near, self.houston = frozenset(near), houston

    def has(self, z):
        return bool(z) and (z in self.near or (self.houston and bool(HOUSTON.match(z))))

    def in_text(self, text):
        """Any ZIP of the area named in the text."""
        return any(self.has(z) for z in ZIP.findall(text or ""))

    def has_address(self, address):
        """The address's own ZIP (the last one, so a street number is never taken for it) is in the area."""
        zips = ZIP.findall(address or "")
        return bool(zips) and self.has(zips[-1])


HOUSTON_AREA = Area(houston=True)


def of(firm):
    return firm.get("area") or HOUSTON_AREA


def miles(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def build(table, zips=(), town=None):
    """table: {zip: (lat, lng, city)}. Returns an Area, or None when no place is known."""
    zips = [z for z in dict.fromkeys(zips) if z]
    points = [table[z][:2] for z in zips if z in table]
    of_town = [v for v in table.values() if town and v[2].lower() == town.strip().lower()]
    if of_town:
        points.append((sum(v[0] for v in of_town) / len(of_town), sum(v[1] for v in of_town) / len(of_town)))
    near = {z for z, v in table.items() if any(miles(p, v[:2]) <= RADIUS_MILES for p in points)} | set(zips)
    if not near:
        return None
    houston = any(HOUSTON.match(z) for z in zips) or (town or "").strip().lower() == "houston"
    return Area(near, houston)


def load_table(cur):
    cur.execute("select zip, lat, lng, city from public.tx_zips where lat is not null and lng is not null")
    return {z: (float(la), float(lo), c or "") for z, la, lo, c in cur.fetchall()}


def attach(cur, firms):
    """Adds "area" to each firm, and the naming query's town where the record has none."""
    if not firms:
        return firms
    table = load_table(cur)
    cur.execute("""select firm_id, town, firm_zip, substring(town_zip from '\\d{5}'), address from firms
                   where firm_id = any(%s)""", ([f["firm_id"] for f in firms],))
    rows = {r[0]: r[1:] for r in cur.fetchall()}
    for f in firms:
        town, firm_zip, town_zip, address = rows.get(f["firm_id"], (None, None, None, None))
        in_address = ZIP.findall(address or "")
        zips = [firm_zip, town_zip] + in_address[-1:]
        if not town and not any(zips):
            cur.execute("""select r.town_zip from agent_run_firms m join agent_runs r using (run_id)
                            where m.firm_id = %s and r.town_zip is not null order by r.checked_at desc limit 1""",
                        (f["firm_id"],))
            named_for = (cur.fetchone() or [None])[0] or ""          # 'Plano, TX 75024'
            zips = ZIP.findall(named_for)
            town = named_for.split(",")[0].strip() or None
            if town:
                f["town"] = town
        f["area"] = build(table, zips, town)
    return firms
