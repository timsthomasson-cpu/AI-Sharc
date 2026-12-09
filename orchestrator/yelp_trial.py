"""Trial of the Yelp Places API reader on Railway (RUN_TASK=yelp_trial).

Looks up a few Houston firms from the central firm list through the Yelp
Places API (harness/aisharc_harness/evidence/yelp_api.py) and prints outcomes:
whether a listing was found, how, its rating and review count, and how many
API calls were used. Nothing is written to the database, and the key is never
printed.

RUN_TRIAL_LIMIT sets how many firms (default 3). Each firm uses 1-2 calls.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.path.join(os.path.dirname(HERE), "harness")
sys.path.insert(0, HARNESS)

import db  # noqa: E402


def main():
    from aisharc_harness.evidence import yelp_api as ya

    limit = int(os.environ.get("RUN_TRIAL_LIMIT", "3"))
    if not ya.api_key():
        print("YELP_API_KEY not set")
        return 1
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(
            """select firm_id, name, unique_primary_phone
                 from public.firms
                where town ilike 'houston' and unique_primary_phone is not null
                  and coalesce(service_type, 'not_set') <> 'commercial'
                  and coalesce(firm_status, 'in business') = 'in business'
                order by firm_id limit %s""", (limit,))
        firms = cur.fetchall()
    print("Yelp API trial: %d Houston firms; key set" % len(firms))
    summary, calls, failed = {}, 0, False
    for firm_id, name, phone in firms:
        r = ya.read_yelp_listing(name, "Houston", phone=phone)
        calls += r.calls
        line = "%s | %s | Yelp: %s" % (firm_id, name, r.status)
        if r.found:
            f = r.facts
            line += " | found by %s | rating %s | %s reviews | %s | %s" % (
                r.found_by, f.get("rating"), f.get("review_count"),
                ", ".join(f.get("categories") or []) or "no categories", r.url)
        else:
            line += " | %s" % r.reason
        print(line)
        summary[r.status] = summary.get(r.status, 0) + 1
        if r.status == "not_checked":
            failed = True
            break  # a key or plan problem: stop rather than spend more calls
    print("summary: %s; Yelp API calls used: %d" % (summary, calls))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
