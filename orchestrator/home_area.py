#!/usr/bin/env python3
"""Home-area grades and the Not readable re-try (Spec v2.37, Tim 2027-01-01).

RUN_TASK=home_area_audit
    Every gradable firm with no current official audit is audited for its home area: the town and ZIP of its own
    address, with the task 2 wording, query_id hvac-<town>-<zip>-t2 (s.8, s.13). Gradable: firm status active or
    'in business', verified, not a directory listing, not a national brand's head-office listing, never Chill Zone.
    The home ZIP comes from the firm record's ZIP, then the ZIP or town in its address, then the address on its
    Google listing (Place Details, address field only). A ZIP found that way is written to an empty firm_zip
    (enrich, never overwrite). A firm with none of these is printed as NOT_GRADABLE no home area.
    HOME_LIMIT takes only the first N firms; HOME_BATCH (default 60) is the most firms in one audit run.
    DRY_RUN=1 prints the plan and audits nothing.

RUN_TASK=not_readable_retry
    Firms whose latest audit for a query could not read the site on AI Sharc's side (public.not_readable_firms) are
    audited again, at most once a night for 3 nights after the failed audit (s.4.1, v2.37 rule 3).
"""
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "harness"))

ZIP = re.compile(r"\b(7[5-9]\d{3}|88[5-9]\d{2})\b")
BRANDS = re.compile(r"(home depot|service experts|aire serv|one hour heating|\bars\b|rescue rooter|stanley steemer|"
                    r"lowe'?s|sears home|johnson controls|trane\b|carrier corporation)", re.I)
GRADABLE_SQL = """
select f.firm_id, f.name, f.firm_zip, f.address, f.google_place_id
  from firms f
 where (f.firm_status is null or f.firm_status = 'in business')
   and f.verification_status = 'verified'
   and f.firm_id not like 'chill-zone%%'
   and coalesce(f.notes, '') !~ 'Merged into|no longer audited'
   and not exists (select 1 from official_audits o where o.firm_id = f.firm_id and o.current_official)
   and not exists (select 1 from not_readable_firms n where n.firm_id = f.firm_id)
 order by f.firm_zip nulls last, f.firm_id"""


def slug(town):
    return re.sub(r"[^a-z0-9]", "", (town or "").lower())


def zip_from_address(address):
    zips = ZIP.findall(address or "")
    return zips[-1] if zips else None


def town_from_address(address):
    """'123 Main St, Waco, TX 76710' or 'Waco, TX' -> 'Waco'."""
    parts = [p.strip() for p in (address or "").split(",")]
    for i, p in enumerate(parts):
        if re.match(r"^(TX|Texas)\b", p) and i > 0:
            return parts[i - 1]
    return None


def query_id_for(zip_code, town):
    t = slug(town)
    return "hvac-%s-%s-t2" % (t, zip_code) if t and zip_code else None


def _zip5(z):
    m = re.match(r"\s*(\d{5})", z or "")
    return m.group(1) if m else None


def _city(cur, z):
    if not z:
        return None
    cur.execute("select city from public.tx_zips where zip = %s", (z,))
    row = cur.fetchone()
    return row[0] if row and row[0] else None


def home_area(cur, firm, key=None, request=None):
    """(query_id, zip, source) or (None, None, reason).

    Tries, in order: the firm record ZIP, the address ZIP, the address town (its lowest ZIP), the Google
    listing address. A ZIP+4 is cut to five digits. A ZIP that is not in tx_zips (a PO-box or single-business
    ZIP such as 78630 or 77492) is passed over for the next source."""
    fid, name, firm_zip, address, pid = firm
    tried = []
    for z, src in ((_zip5(firm_zip), "firm record ZIP"), (_zip5(zip_from_address(address)), "address ZIP")):
        if z:
            city = _city(cur, z)
            if city:
                return query_id_for(z, city), z, src
            tried.append(z)
    town = town_from_address(address)
    if town:
        cur.execute("select min(zip) from public.tx_zips where lower(city) = lower(%s)", (town,))
        z = cur.fetchone()[0]
        city = _city(cur, z)
        if city:
            return query_id_for(z, city), z, "address town"
    if pid and key:
        from aisharc_harness.evidence import google_places as GP
        req = request or GP._request
        status, data, _ = req("GET", GP.PLACES_BASE + urllib.parse.quote(pid, safe=""), GP._headers(key, "formattedAddress"))
        if status == 200 and isinstance(data, dict):
            fa = data.get("formattedAddress")
            z = _zip5(zip_from_address(fa))
            city = _city(cur, z)
            if city:
                return query_id_for(z, city), z, "Google listing address"
            t = town_from_address(fa)
            if t:
                cur.execute("select min(zip) from public.tx_zips where lower(city) = lower(%s)", (t,))
                z = cur.fetchone()[0]
                city = _city(cur, z)
                if city:
                    return query_id_for(z, city), z, "Google listing town"
            if z:
                tried.append(z)
    if tried:
        return None, None, "ZIP %s not in tx_zips" % ", ".join(tried)
    return None, None, "no home area"


def batches(groups, size):
    for qid, ids in groups.items():
        for i in range(0, len(ids), size):
            yield qid, ids[i:i + size]


def audit_groups(groups, size, dry):
    import railway_start
    done = failed = 0
    for qid, ids in batches(groups, size):
        print("AUDIT %s: %d firms" % (qid, len(ids)))
        if dry:
            continue
        os.environ["RUN_FIRM_IDS"] = ",".join(ids)
        os.environ["PILOT_QUERY_PREFIXES"] = qid[:-3]
        code = railway_start.run(qid)
        if code == 0:
            done += len(ids)
        else:
            failed += len(ids)
            print("audit run for %s failed (exit %s)" % (qid, code))
    return done, failed


def main():
    from db import connect
    from aisharc_harness.evidence import google_places as GP
    key = GP.api_key()
    dry = os.environ.get("DRY_RUN") == "1"
    limit = int(os.environ.get("HOME_LIMIT") or 0)
    size = int(os.environ.get("HOME_BATCH") or 60)
    groups, not_gradable, brands = {}, 0, 0
    with connect() as con, con.cursor() as cur:
        cur.execute(GRADABLE_SQL)
        firms = cur.fetchall()
        if limit:
            firms = firms[:limit]
        print("home_area_audit: %d gradable firms with no grade (%s)" % (len(firms), "dry run" if dry else "auditing"))
        for firm in firms:
            if BRANDS.search(firm[1] or ""):
                brands += 1
                print("NOT_GRADABLE %s: national brand" % firm[0])
                continue
            qid, z, src = home_area(cur, firm, key)
            if not qid:
                not_gradable += 1
                print("NOT_GRADABLE %s: %s" % (firm[0], src))
                continue
            if not firm[2] and not dry:
                cur.execute("update firms set firm_zip = %s where firm_id = %s and firm_zip is null", (z, firm[0]))
            groups.setdefault(qid, []).append(firm[0])
        con.commit()
    print("home areas: %d queries for %d firms; not gradable %d; national brands %d"
          % (len(groups), sum(len(v) for v in groups.values()), not_gradable, brands))
    done, failed = audit_groups(groups, size, dry)
    print("home_area_audit done: audited %d, failed %d" % (done, failed))
    return 0


def retry_main():
    from db import connect
    dry = os.environ.get("DRY_RUN") == "1"
    with connect() as con, con.cursor() as cur:
        cur.execute("""select query_id, array_agg(firm_id order by firm_id) from public.not_readable_firms
                        where tries between 1 and 3 and last_tried < now() - interval '20 hours'
                          and firm_id not like 'chill-zone%%'
                        group by query_id order by query_id""")
        groups = {q: list(ids) for q, ids in cur.fetchall()}
    print("not_readable_retry: %d firms in %d queries" % (sum(len(v) for v in groups.values()), len(groups)))
    done, failed = audit_groups(groups, int(os.environ.get("HOME_BATCH") or 60), dry)
    print("not_readable_retry done: audited %d, failed %d" % (done, failed))
    return 0


def google_recheck_main():
    """RUN_TASK=google_recheck: re-audit firms whose current official audit could not read Google
    (G6.1 note 'Places API returned HTTP ...'), each in the query of that audit. REAUDIT_SINCE (ISO time,
    default 48 hours ago) limits it to audits loaded after that time. Same batching as the home-area run."""
    from db import connect
    dry = os.environ.get("DRY_RUN") == "1"
    since = os.environ.get("REAUDIT_SINCE") or None
    with connect() as con, con.cursor() as cur:
        cur.execute("""select o.query_id, array_agg(distinct o.firm_id order by o.firm_id)
                         from public.official_audits o
                         join public.audit_rows r on r.audit_id = o.audit_id
                        where o.current_official
                          and o.checked_at >= coalesce(%s::timestamptz, now() - interval '48 hours')
                          and r.item like 'G6.1%%'
                          and r.evidence_note ~ 'Places API returned HTTP'
                          and o.firm_id not like 'chill-zone%%'
                        group by o.query_id order by o.query_id""", (since,))
        groups = {q: list(ids) for q, ids in cur.fetchall()}
    print("google_recheck: %d firms in %d queries" % (sum(len(v) for v in groups.values()), len(groups)))
    done, failed = audit_groups(groups, int(os.environ.get("HOME_BATCH") or 60), dry)
    print("google_recheck done: audited %d, failed %d" % (done, failed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
