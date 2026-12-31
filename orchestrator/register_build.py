#!/usr/bin/env python3
"""Build an area's firm list from the state licence register (RUN_TASK=register_build).

Spec v2.36 amendment 5 (Tim, 2026-12-31: "If a firm is on our website and wants to see a preliminary report card,
they need to be able to find their firm"; approved with both recommended answers):

  1. Licences: every A/C Contractor licence in reference.tdlr_ac_contractors with an expiry on or after today in
     REGISTER_COUNTIES (comma list, e.g. "Collin,Dallas,Denton").
  2. Skipped when a firm already holds that licence number.
  3. One Google Places text search per licence, "<licence name>, <county> County, TX", with a Text Search Pro field
     mask (no rating fields). A listing is accepted when its name matches (firm_lookup.name_matches) and its
     address ZIP is in the counties; several different matching listings is not accepted.
  4. Accepted: if a firm already holds the listing's place ID, website or phone at 70% confidence or more
     (firm_lookup.holder, Spec v2.32), the licence is added to that firm where its licence fields are empty
     (enrich, never overwrite). Otherwise a new verified firm is created from the listing, discovery_source
     'TDLR register <date>'. Printed as NEW_FIRM lines for the audit that follows.
  5. Not accepted: kept as a firm record with firm_status 'register only' and verification_status 'unverified'
     (Tim: yes), so the website search can find it; not graded and not compared with the shopping agents.

DRY_RUN=1 writes nothing. REGISTER_MAX_CALLS (default 3000) stops before any call when more would be needed.
RUN_LIMIT takes only the first N licences (for a trial).
"""
import datetime
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "harness"))

import firm_area as FA  # noqa: E402
import firm_lookup as FL  # noqa: E402
from aisharc_harness.evidence import google_places as GP  # noqa: E402

TODAY = datetime.date.today().isoformat()
PRO_FIELDS = ",".join("places." + f for f in (
    "id", "displayName", "formattedAddress", "nationalPhoneNumber", "internationalPhoneNumber", "websiteUri",
    "businessStatus"))
LICENCE_TYPE = "A/C Contractor"


def slug(name):
    s = (name or "").lower().replace("&", " and ").replace("'", "").replace("\u2019", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "firm"


def tidy(name):
    """Register names are upper case; 'LONE STAR COMFORTAIRE INC DBA AIR FLO' -> 'Lone Star Comfortaire Inc Dba Air Flo'."""
    return " ".join(w if any(c.isdigit() for c in w) else w.capitalize() for w in (name or "").split())


def search_names(name):
    """The licence name and, for 'X DBA Y', the trading name Y as well (a listing usually shows the trading name)."""
    out = [name]
    m = re.search(r"\b(?:D/?B/?A|T/A)\b\.?\s*(.+)$", name or "", re.I)
    if m and m.group(1).strip():
        out.append(m.group(1).strip())
    return out


def why_not(names, places, area):
    """For the log: how many results matched on name and how many were in the area (counts only, no Google content)."""
    named = sum(1 for p in places if any(FL.name_matches(n, GP._place_name(p)) for n in names))
    inside = sum(1 for p in places if area.has_address(p.get("formattedAddress")))
    return "%d results, %d name match, %d in area" % (len(places), named, inside)


def classify(names, places, area):
    hits = [p for p in places
            if any(FL.name_matches(n, GP._place_name(p)) for n in names) and area.has_address(p.get("formattedAddress"))]
    ids = list(dict.fromkeys(p.get("id") for p in hits if p.get("id")))
    if len(ids) == 1:
        return "accepted", hits[0]
    if len(ids) > 1:
        return "several matches", None
    return "no match", None


def text_search(query, key, request=None):
    request = request or GP._request
    status, data, reason = request("POST", GP.SEARCH_URL, GP._headers(key, PRO_FIELDS), {"textQuery": query, "maxResultCount": 5})
    if status != 200 or not isinstance(data, dict):
        return False, [], GP._http_reason(status, reason)
    return True, list(data.get("places") or []), ""


def area_of(cur, counties):
    """The counties' ZIPs plus every ZIP within firm_area.RADIUS_MILES of them (the same 50-mile area the firm
    lookup uses): a firm licensed in Collin County may list a Dallas or Denton address."""
    cur.execute("select zip from public.tx_zips where county = any(%s)", ([c + " County" for c in counties],))
    zips = [r[0] for r in cur.fetchall()]
    table = FA.load_table(cur)
    area = FA.build(table, zips) or FA.Area(zips)
    return Place(area, {table[z][2].strip().lower() for z in table if area.has(z) and table[z][2]})


class Place:
    """The area, plus its town names: a service-area business hides its street address on Google, so its
    formattedAddress is only "Plano, TX, USA", with no ZIP. Such an address is in the area when its town is."""

    def __init__(self, area, towns):
        self.area, self.towns = area, towns

    def has_address(self, address):
        if self.area.has_address(address):
            return True
        if address and not FA.ZIP.findall(address):
            parts = [x.strip().lower() for x in address.split(",")]
            return len(parts) >= 2 and parts[0] in self.towns and parts[1] in ("tx", "texas")
        return False


def free_id(cur, base):
    fid, n = base, 1
    while True:
        cur.execute("select 1 from firms where firm_id = %s", (fid,))
        if not cur.fetchone():
            return fid
        n += 1
        fid = "%s-%d" % (base, n)


def main():
    from db import connect
    key = GP.api_key()
    counties = [c.strip() for c in os.environ.get("REGISTER_COUNTIES", "").split(",") if c.strip()]
    if not key or not counties:
        print("register_build: needs the Google key and REGISTER_COUNTIES")
        return 1
    dry = os.environ.get("DRY_RUN") == "1"
    cap = int(os.environ.get("REGISTER_MAX_CALLS", "3000"))
    limit = int(os.environ.get("RUN_LIMIT", "0") or 0)
    out = {"accepted new": 0, "licence added to a firm": 0, "held (below 70%)": 0, "several matches": 0,
           "no match": 0, "search failed": 0}
    with connect() as con, con.cursor() as cur:
        cur.execute("""select t.name, t.county, t.licence_number, t.licence_expiration_date
                         from reference.tdlr_ac_contractors t
                        where t.county = any(%s) and t.licence_expiration_date >= current_date
                          and not exists (select 1 from firms f where f.licence_number =
                                          ltrim(regexp_replace(t.licence_number, '\\D', '', 'g'), '0'))
                        order by t.county, t.name""", (counties,))
        lic = cur.fetchall()
        if limit:
            lic = lic[:limit]
        print("register_build: %s, %d licences to look up (%s)" % (", ".join(counties), len(lic), "dry run" if dry else "writing"))
        if len(lic) > cap:
            print("register_build: %d calls would exceed the limit of %d; stopped before any call (ask Tim)" % (len(lic), cap))
            return 2
        area = area_of(cur, counties)
        fails = 0
        for name, county, number, expiry in lic:
            number = (re.sub(r"\D", "", number or "").lstrip("0")) or None
            names = search_names(name)
            ok, places, reason = text_search("%s, %s County, TX" % (names[-1], county), key)
            if not ok:
                out["search failed"] += 1
                fails += 1
                print("search failed: %s (%s)" % (name, reason))
                if fails >= 5 and sum(out.values()) == fails:
                    print("register_build: first 5 searches failed; stopped")
                    break
                continue
            outcome, place = classify(names, places, area)
            if outcome == "accepted":
                pid, site = place.get("id"), place.get("websiteUri")
                phone = place.get("nationalPhoneNumber") or place.get("internationalPhoneNumber")
                probe = {"firm_id": "register-" + (number or slug(name)), "name": GP._place_name(place) or name,
                         "town": county}
                row, clash, _ = FL.holder(cur, probe, pid, site, phone, place.get("formattedAddress"))
                if clash:
                    out["held (below 70%)"] += 1
                    print("held: %s -> %s" % (name, clash))
                    outcome = "held"
                elif row:
                    out["licence added to a firm"] += 1
                    print("licence %s added to %s (%s)" % (number, row[0], name))
                    if not dry:
                        cur.execute("""update firms set licence_number = coalesce(licence_number, %s), licence_type = coalesce(licence_type, %s),
                                         licence_expiration_date = coalesce(licence_expiration_date, %s), google_place_id = coalesce(google_place_id, %s)
                                       where firm_id = %s and (licence_number is null or licence_number = %s)""",
                                    (number, LICENCE_TYPE, expiry, pid, row[0], number))
                    continue
                else:
                    disp = GP._place_name(place) or tidy(name)
                    fid = free_id(cur, slug(disp))
                    out["accepted new"] += 1
                    print("NEW_FIRM %s (%s; licence %s)" % (fid, disp, number))
                    zips = FA.ZIP.findall(place.get("formattedAddress") or "")
                    if not dry:
                        cur.execute("""insert into firms (firm_id, name, trade, query, county, address, firm_zip, website_url, unique_primary_phone,
                                         google_place_id, licence_number, licence_type, licence_expiration_date, verification_status, service_type,
                                         first_seen_date, discovery_source, discovery_note, service_area_source, merged_from, service_area_zips, service_area_towns)
                                       values (%s,%s,'HVAC','AC repair',%s,%s,%s,%s,%s,%s,%s,%s,%s,'verified','not_set',current_date,%s,%s,'not_checked','[]','[]','[]')""",
                                    (fid, disp, county, place.get("formattedAddress"), zips[-1] if zips else None, site, phone, pid,
                                     number, LICENCE_TYPE, expiry, "TDLR register %s" % TODAY,
                                     "Licence name %s; Google listing found by register name and county (Spec v2.36 amendment 5)." % name))
                    continue
            if outcome != "held":
                out[outcome] += 1
                print("%s: %s (%s)" % (outcome, name, why_not(names, places, area)))
            fid = free_id(cur, slug(tidy(name)))
            if not dry:
                cur.execute("""insert into firms (firm_id, name, trade, query, county, licence_number, licence_type, licence_expiration_date,
                                 verification_status, firm_status, service_type, first_seen_date, discovery_source, discovery_note,
                                 service_area_source, merged_from, service_area_zips, service_area_towns)
                               values (%s,%s,'HVAC','AC repair',%s,%s,%s,%s,'unverified','register only','not_set',current_date,%s,%s,'not_checked','[]','[]','[]')""",
                            (fid, tidy(name), county, number, LICENCE_TYPE, expiry, "TDLR register %s" % TODAY,
                             "Register only, not yet found: %s (Spec v2.36 amendment 5)." % outcome))
            if not dry and sum(out.values()) % 50 == 0:
                con.commit()
        if not dry:
            con.commit()
    print("register_build done: %s; Google calls used: %d" % (", ".join("%s %d" % kv for kv in out.items()), sum(out.values())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
