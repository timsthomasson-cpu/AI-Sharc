"""One-off trial of the v2.14 listing readers on Railway (RUN_TASK=reader_trial).

Reads Google (Places API) and Yelp (web search, then the rendered page) for a few
Houston firms from the central firm list and prints only outcomes: whether a
listing was found, how the place ID was accepted, whether name / phone / website
match, and why a read stopped. Google's wording and figures are never printed or
stored (Spec v2.14 s.4); nothing is written to the database.

RUN_TRIAL_LIMIT sets how many firms (default 5).
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.path.join(os.path.dirname(HERE), "harness")
sys.path.insert(0, HARNESS)

import db  # noqa: E402


def digits(p):
    d = re.sub(r"\D", "", p or "")
    return d[-10:] if len(d) >= 10 else None


def host(u):
    if not u:
        return None
    h = re.sub(r"^https?://", "", u.strip().lower()).split("/")[0]
    return h[4:] if h.startswith("www.") else h


def main():
    from aisharc_harness.evidence import google_places as gp
    from aisharc_harness.evidence import google_yelp as gy

    os.chdir(HARNESS)
    limit = int(os.environ.get("RUN_TRIAL_LIMIT", "5"))
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(
            """select firm_id, name, unique_primary_phone, website_url, google_place_id, yelp_url
                 from public.firms
                where town ilike 'houston' and unique_primary_phone is not null
                  and website_url is not null and coalesce(service_type, 'not_set') <> 'commercial'
                  and coalesce(firm_status, 'in business') = 'in business'
                order by firm_id limit %s""", (limit,))
        firms = cur.fetchall()
    print("reader trial: %d Houston firms; key set: Google %s, Brave %s"
          % (len(firms), bool(os.environ.get("GOOGLE_PLACES_API_KEY")),
             bool(os.environ.get("BRAVE_SEARCH_API_KEY"))))
    summary = {"google": {}, "yelp": {}}
    for firm_id, name, phone, website, gpid, yurl in firms:
        print("--- %s" % firm_id)
        g = gp.read_google_listing(name, "Houston", recorded_place_id=gpid,
                                   phones=[phone], websites=[website])
        line = "Google: %s" % g.status
        if g.found:
            f = g.facts
            line += " | place ID via %s | name match %s | phone match %s | website match %s | business status %s" % (
                g.place_id_source,
                (f.get("name") or "").strip().lower() == (name or "").strip().lower(),
                digits(f.get("phone")) == digits(phone),
                host(f.get("website")) == host(website),
                g.business_status)
        else:
            line += " | %s" % g.reason
        print(line)
        summary["google"][g.status] = summary["google"].get(g.status, 0) + 1
        y = gy.fetch_yelp(name, yurl, town="Houston")
        st = y.get("platform_status")
        line = "Yelp: %s | method %s" % (st, y.get("method"))
        if st == "found":
            line += " | found by %s | phone match %s" % (y.get("found_by"), digits(y.get("phone")) == digits(phone))
        else:
            line += " | %s" % y.get("reason")
        print(line)
        summary["yelp"][st] = summary["yelp"].get(st, 0) + 1
    print("summary: %s" % summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
