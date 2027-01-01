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

Amendment 5a (Tim 2026-12-31: "Yes"), after the first Plano build:
  - Two calls: a Text Search Pro call (place ID, name, address, types, business status), then, only for an
    accepted listing that no firm already holds by place ID, one Place Details call for the phone and website.
  - Business-type check: a listing is accepted only when its Google types include a trade contractor type or
    its name has an HVAC word. A licence in an individual's name ("LAST, FIRST") needs a listing whose name
    holds both names.
  - Same firm at another street address: a hold below 70% whose name scores 0.95 or more (or the name is the
    website address) with the same website or phone adds the licence to that firm.
  - Every licence read is recorded in public.register_licences, so a licence added to a firm that already holds
    another licence is not looked up again.
RUN_TASK=register_cleanup re-checks the firms the first Plano build created (see cleanup()).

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
    "id", "displayName", "formattedAddress", "types", "primaryType", "businessStatus"))
CONTACT_FIELDS = "id,nationalPhoneNumber,internationalPhoneNumber,websiteUri"
TYPE_FIELDS = "id,displayName,types,primaryType"
TRADE_TYPES = {"hvac_contractor", "plumber", "electrician", "general_contractor", "roofing_contractor"}
HVAC_WORD = re.compile(r"\b(air|heat|heating|cool|cooling|hvac|a/c|ac|mechanical|refrigeration|comfort|climate|duct|ducts)\b", re.I)
PERSON = re.compile(r"^\s*([A-Z][A-Z'\-]+(?:\s+(?:JR|SR|II|III))?)\s*,\s*([A-Z][A-Z'\-]+)", re.I)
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


NOT_HVAC_TYPES = {"airport", "airline", "moving_company", "storage", "car_rental", "truck_dealer", "car_repair",
                  "insurance_agency", "financial_planner", "accounting", "hotel", "university", "school", "hospital"}
NOT_HVAC_WORD = re.compile(r"\b(cargo|airport|airways|airlines?|aviation|brakes?|tool rental|quickbooks)\b", re.I)


def trade_ok(place):
    """A trade contractor type, or an HVAC word in the name; never a listing whose type or name says it is another
    kind of business (1 Jan 2027: Alaska Air Cargo, Wilson Air Center, an air-brake shop and a tool rental passed
    on the word 'air')."""
    types = set(place.get("types") or []) | {place.get("primaryType") or ""}
    name = GP._place_name(place) or ""
    if NOT_HVAC_WORD.search(name) or (types & NOT_HVAC_TYPES and not types & TRADE_TYPES):
        return False
    return bool(types & TRADE_TYPES) or bool(HVAC_WORD.search(name))


def person_ok(licence_name, place):
    """A licence in an individual's name ("JONES, CHRIS") fits only a listing whose name holds both names."""
    m = PERSON.match(licence_name or "")
    if not m or re.search(r"\b(INC|LLC|CO|CORP|LP|LTD|COMPANY)\b", licence_name, re.I):
        return True
    words = set(re.findall(r"[a-z']+", (GP._place_name(place) or "").lower()))
    last, first = m.group(1).split()[0].lower(), m.group(2).lower()
    return last in words and first in words


def fits(names, place, area):
    return (any(FL.name_matches(n, GP._place_name(place)) for n in names) and area.has_address(place.get("formattedAddress"))
            and trade_ok(place) and person_ok(names[0], place))


SAME_NAME = re.compile(r"(?:same|close) name \(score (\d\.\d\d)\)")


def same_firm(why):
    """Amendment 5a: the hold is only the street address; the name scores 0.95+ (or is the website address) and
    the website or phone is the same."""
    why = why or ""
    m = SAME_NAME.search(why)
    named = (m and float(m.group(1)) >= 0.95) or "the name is the website address" in why
    return bool(named and ("same website" in why or "same phone" in why)
                and "different street addresses" in why and "brand website shared" not in why)


def classify(names, places, area):
    hits = [p for p in places if fits(names, p, area)]
    ids = list(dict.fromkeys(p.get("id") for p in hits if p.get("id")))
    if len(ids) == 1:
        return "accepted", hits[0]
    if len(ids) > 1:
        return "several matches", None
    return "no match", None


def details(pid, key, fields, request=None):
    request = request or GP._request
    import urllib.parse
    status, data, reason = request("GET", GP.PLACES_BASE + urllib.parse.quote(pid, safe=""), GP._headers(key, fields))
    if status != 200 or not isinstance(data, dict):
        return False, {}, GP._http_reason(status, reason)
    return True, data, ""


def record(cur, number, fid, outcome):
    if number:
        cur.execute("""insert into public.register_licences (licence_number, licence_type, firm_id, outcome, checked_on)
                       values (%s, %s, %s, %s, current_date)
                       on conflict (licence_number, licence_type) do update set firm_id = excluded.firm_id,
                         outcome = excluded.outcome, checked_on = excluded.checked_on""", (number, LICENCE_TYPE, fid, outcome))


def add_licence(cur, fid, number, expiry, pid):
    cur.execute("""update firms set licence_number = coalesce(licence_number, %s), licence_type = coalesce(licence_type, %s),
                     licence_expiration_date = coalesce(licence_expiration_date, %s), google_place_id = coalesce(google_place_id, %s)
                   where firm_id = %s and (licence_number is null or licence_number = %s)""",
                (number, LICENCE_TYPE, expiry, pid, fid, number))
    record(cur, number, fid, "licence added to a firm")


def text_search(query, key, request=None):
    request = request or GP._request
    status, data, reason = request("POST", GP.SEARCH_URL, GP._headers(key, PRO_FIELDS), {"textQuery": query, "maxResultCount": 5})
    if status != 200 or not isinstance(data, dict):
        return False, [], GP._http_reason(status, reason)
    return True, list(data.get("places") or []), ""


def city_of(address):
    """'123 Main St, Austin, TX 78701, USA' -> 'Austin'."""
    parts = [x.strip() for x in (address or "").split(",")]
    for i, x in enumerate(parts):
        if re.match(r"^(TX|Texas)\b", x) and i > 0:
            return parts[i - 1]
    return None


class AnyTexas:
    """REGISTER_COUNTIES=NO_COUNTY (Tim, 1 Jan 2027: "search them with the name 'Texas'"): licences with no county or
    'Out Of State' are searched as "<name>, TX", and a listing anywhere in Texas is in the area."""

    def has_address(self, address):
        a = address or ""
        return bool(re.search(r",\s*(TX|Texas)\b", a)) or bool(re.search(r"\b(7[5-9]\d{3}|88[5-9]\d{2})\b", a) and "USA" in a)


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
    no_county = counties == ["NO_COUNTY"]
    cap = int(os.environ.get("REGISTER_MAX_CALLS") or "3000")
    limit = int(os.environ.get("RUN_LIMIT") or 0)
    out = {"accepted new": 0, "licence added to a firm": 0, "held (below 70%)": 0, "several matches": 0,
           "no match": 0, "search failed": 0, "details calls": 0}
    with connect() as con, con.cursor() as cur:
        cur.execute("""select t.name, t.county, t.licence_number, t.licence_expiration_date
                         from reference.tdlr_ac_contractors t
                        where (t.county = any(%s) or (%s and (t.county is null or t.county = 'Out Of State')))
                          and t.licence_expiration_date >= current_date
                          and not exists (select 1 from firms f where f.licence_number =
                                          ltrim(regexp_replace(t.licence_number, '\\D', '', 'g'), '0'))
                          and not exists (select 1 from public.register_licences r where r.licence_type = %s
                                          and r.licence_number = ltrim(regexp_replace(t.licence_number, '\\D', '', 'g'), '0'))
                        order by t.county, t.name""", (counties, no_county, LICENCE_TYPE))
        lic = cur.fetchall()
        if limit:
            lic = lic[:limit]
        print("register_build: %s, %d licences to look up (%s)" % (", ".join(counties), len(lic), "dry run" if dry else "writing"))
        if len(lic) > cap:
            print("register_build: %d calls would exceed the limit of %d; stopped before any call (ask Tim)" % (len(lic), cap))
            return 2
        area = AnyTexas() if no_county else area_of(cur, counties)
        fails = 0
        for name, county, number, expiry in lic:
            number = (re.sub(r"\D", "", number or "").lstrip("0")) or None
            names = search_names(name)
            where = "TX" if no_county or not county or county == "Out Of State" else "%s County, TX" % county
            ok, places, reason = text_search("%s, %s" % (names[-1], where), key)
            if not ok:
                out["search failed"] += 1
                fails += 1
                print("search failed: %s (%s)" % (name, reason))
                if fails >= 5 and out["search failed"] == fails and sum(v for k, v in out.items() if k not in ("search failed", "details calls")) == 0:
                    print("register_build: first 5 searches failed; stopped")
                    break
                continue
            outcome, place = classify(names, places, area)
            if outcome == "accepted":
                pid = place.get("id")
                cur.execute("select firm_id from firms where google_place_id = %s and coalesce(notes, '') !~ 'Merged into' limit 1", (pid,))
                on_pid = cur.fetchone()
                if on_pid:
                    out["licence added to a firm"] += 1
                    print("licence %s added to %s (%s; same place)" % (number, on_pid[0], name))
                    if not dry:
                        add_licence(cur, on_pid[0], number, expiry, pid)
                    continue
                ok2, extra, reason2 = details(pid, key, CONTACT_FIELDS)
                out["details calls"] += 1
                site = extra.get("websiteUri")
                phone = extra.get("nationalPhoneNumber") or extra.get("internationalPhoneNumber")
                probe = {"firm_id": "register-" + (number or slug(name)), "name": GP._place_name(place) or name,
                         "town": county if county and county != "Out Of State" else city_of(place.get("formattedAddress"))}
                row, clash, scores = FL.holder(cur, probe, pid, site, phone, place.get("formattedAddress"))
                if clash and scores and same_firm(scores[0][2]):
                    row, clash = (scores[0][1],), None
                    print("same firm at another street address: %s -> %s" % (name, scores[0][1]))
                if clash:
                    out["held (below 70%)"] += 1
                    print("held: %s -> %s" % (name, clash))
                    outcome = "held"
                elif row:
                    out["licence added to a firm"] += 1
                    print("licence %s added to %s (%s)" % (number, row[0], name))
                    if not dry:
                        add_licence(cur, row[0], number, expiry, pid)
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
                        record(cur, number, fid, "accepted new")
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
                record(cur, number, fid, "register only: " + outcome)
            if not dry and sum(v for k, v in out.items() if k != "details calls") % 50 == 0:
                con.commit()
        if not dry:
            con.commit()
    print("register_build done: %s; Google text searches: %d" % (", ".join("%s %d" % kv for kv in out.items()),
          sum(v for k, v in out.items() if k != "details calls")))
    return 0


def cleanup():
    """Amendment 5a clean-up of the first Plano build: each firm it created is re-checked against the
    business-type and individuals' rules (one Place Details call for its types). A firm that fails becomes
    register-only and loses the wrong listing's place ID, website, phone and address (Tim's standing rule: unlink
    the link that looks wrong); the firms that pass are printed as PASS lines for the audit."""
    from db import connect
    key = GP.api_key()
    dry = os.environ.get("DRY_RUN") == "1"
    out = {"pass": 0, "fail": 0, "read failed": 0}
    with connect() as con, con.cursor() as cur:
        cur.execute("""select firm_id, google_place_id, discovery_note, licence_number from firms
                        where discovery_source like 'TDLR register%%' and firm_status is null and google_place_id is not null
                        order by firm_id""")
        rows = cur.fetchall()
        print("register_cleanup: %d firms to re-check (%s)" % (len(rows), "dry run" if dry else "writing"))
        for fid, pid, note, number in rows:
            m = re.search(r"Licence name (.+?); Google listing", note or "")
            lname = m.group(1) if m else ""
            ok, place, reason = details(pid, key, TYPE_FIELDS)
            if not ok:
                out["read failed"] += 1
                print("read failed: %s (%s)" % (fid, reason))
                continue
            if trade_ok(place) and person_ok(lname, place):
                out["pass"] += 1
                print("PASS %s" % fid)
                continue
            out["fail"] += 1
            print("FAIL %s (licence name %s; not an HVAC listing for this licence)" % (fid, lname))
            if not dry:
                cur.execute("""update firms set firm_status = 'register only', verification_status = 'unverified',
                                 google_place_id = null, website_url = null, unique_primary_phone = null, address = null, firm_zip = null,
                                 discovery_note = coalesce(discovery_note, '') || ' Re-checked %s: the Google listing was not an HVAC listing for this licence, so it was unlinked (Spec v2.36 amendment 5a).'
                               where firm_id = %%s""" % TODAY, (fid,))
                record(cur, number, fid, "register only: wrong listing removed")
        if not dry:
            con.commit()
    print("register_cleanup done: %s" % ", ".join("%s %d" % kv for kv in out.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
