#!/usr/bin/env python3
"""Google rating and review count for a report (RUN_TASK=report_google, RUN_QUERY_ID=<query_id>).

Spec v2.36 amendment 4 (Tim, 2026-12-30): a report that shows a firm's Google rating and review count reads
them fresh from the Google Places API when the report is built.

  - Firms: those whose current official audit for RUN_QUERY_ID passed G6.1 (the Google listing is confirmed as
    the firm's), using the place ID that audit recorded (firms.google_place_id, else the place ID in the G6.1
    evidence). RUN_FIRM_IDS narrows the list. No Google search is made.
  - One place-details call per firm, field mask id,rating,userRatingCount only (Place Details Enterprise).
  - The figures go to the hand-off table staging.report_google_live, which the report build reads and then
    empties. Rows older than 24 hours are deleted when this task starts, and this query's earlier rows are
    replaced, so nothing is held longer than a day. The figures are never printed or logged: the log has
    counts only.
  - More than RUN_GOOGLE_MAX calls (default 1000) stops before any call, for Tim to decide (cost).
"""
import os
import re
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "harness"))

import db  # noqa: E402

FIELDS = "id,rating,userRatingCount"
PLACE_ID_RE = re.compile(r"place ID (ChIJ[\w-]+)")

FIRMS_SQL = """
select oa.firm_id, f.google_place_id, ar.evidence_note
  from public.official_audits oa
  join public.firms f on f.firm_id = oa.firm_id
  join public.audit_rows ar on ar.audit_id = oa.audit_id and ar.item like 'G6.1%%'
 where oa.current_official and oa.query_id = %s and ar.result like 'Pass%%'
"""


def place_id_for(stored, evidence):
    if stored:
        return stored
    m = PLACE_ID_RE.search(evidence or "")
    return m.group(1) if m else None


def read_rating(place_id, key, request=None):
    """(ok, rating, count, reason). Figures live in memory only."""
    from aisharc_harness.evidence import google_places as gp
    request = request or gp._request
    url = gp.PLACES_BASE + urllib.parse.quote(place_id, safe="")
    status, data, reason = request("GET", url, gp._headers(key, FIELDS))
    if status != 200 or not isinstance(data, dict):
        return False, None, None, gp._http_reason(status, reason)
    return True, data.get("rating"), data.get("userRatingCount"), ""


def pick_firms(rows, only=None):
    out = {}
    for firm_id, stored, evidence in rows:
        if only and firm_id not in only:
            continue
        pid = place_id_for(stored, evidence)
        if pid:
            out[firm_id] = pid
    return out


def main(request=None):
    from aisharc_harness.evidence import google_places as gp
    qid = os.environ.get("RUN_QUERY_ID", "").strip()
    if not qid:
        print("report_google: RUN_QUERY_ID is not set")
        return 1
    key = gp.api_key()
    if not key:
        print("report_google: Google Places key not set")
        return 1
    only = {x.strip() for x in os.environ.get("RUN_FIRM_IDS", "").split(",") if x.strip()} or None
    cap = int(os.environ.get("RUN_GOOGLE_MAX", "1000"))
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("delete from staging.report_google_live where read_at < now() - interval '24 hours' or query_id = %s", (qid,))
        cur.execute(FIRMS_SQL, (qid,))
        firms = pick_firms(cur.fetchall(), only)
        print("report_google: %s, %d firms with a confirmed Google listing" % (qid, len(firms)))
        if len(firms) > cap:
            conn.commit()
            print("report_google: %d calls would exceed the limit of %d; stopped before any call (ask Tim)" % (len(firms), cap))
            return 2
        ok_n, fail = 0, {}
        for firm_id, pid in sorted(firms.items()):
            ok, rating, count, reason = read_rating(pid, key, request)
            if not ok:
                fail[reason] = fail.get(reason, 0) + 1
                if ok_n == 0 and sum(fail.values()) >= 5:
                    print("report_google: first 5 calls failed (%s); stopped" % reason)
                    break
                continue
            cur.execute("insert into staging.report_google_live (query_id, firm_id, place_id, rating, review_count)"
                        " values (%s, %s, %s, %s, %s)", (qid, firm_id, pid, rating, count))
            ok_n += 1
        conn.commit()
    print("report_google: %d read, %d failed %s; Google calls used: %d" % (ok_n, sum(fail.values()), fail or "", ok_n + sum(fail.values())))
    return 0 if ok_n else 1


if __name__ == "__main__":
    sys.exit(main())
