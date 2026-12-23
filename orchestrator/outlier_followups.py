#!/usr/bin/env python3
"""Ask the outlier questions on the latest API shopping-query runs (RUN_TASK=outlier_followups).

Shopping Query Prompt v1 ("Outlier questions") and Observation Design Rev 19 section 2.11, approved by Tim:
after the answer and the matching follow-up are saved, the run's firms are compared with their AI Sharc grades
and each outlier is asked about in a follow-up turn of the same session. Tim asked for this on 2026-11-29.

Outliers, per run (ranked firms only):
  - an A or B firm ranked below 10th (in the bottom half when the agent ranked 10 firms or fewer);
  - a C or D firm ranked in the top 5;
  - a firm the agent names that has no AI Sharc grade;
  - an A or B firm (graded for these queries) that the agent did not name at all in the run (added at Tim's
    request 2026-12-01; firms whose address is outside the Houston area are left out). A firm counts as named when any mention in the run, ranked or not, is linked to it or
    matches its name exactly.
A mention counts as a graded firm when it is linked to it, or when its name matches the firm's name exactly
(after lower-casing, '&' -> 'and' and dropping punctuation), as on the rankings sheet.

The questions name the firm only, as the agent wrote it; they never mention AI Sharc, a grade or the rubric:
  1. What made <firm> rank lower than the top 10?   (bottom half of a short list: "... the top half of your list?")
  2. What made <firm> rank in your top 5?
  3. What made <firm> rank #<n> on your list?
  4. What made <firm> not appear on your list?   (the firm's name as on the AI Sharc firm list)
Each question and reply is stored in staging.api_returns as the run's next turn (2, 3, ...). They never change the
recorded answer and are not rank or audit evidence; Claude checks each reason against the firm's audit rows.

Settings: DATABASE_URL, OPENAI_API_KEY and/or META_MODEL_API_KEY; AGENTS (default 'openai-api,meta-api');
QUERY_LIKE (default 'hvac-houston-77002-%'); DRY_RUN=1 lists the questions without asking them.
RUN_FIRM_IDS (comma separated): ask question 4 about just these firms, whatever their grade, on each latest run
that did not name them; the outlier rules above are not used. Example: RUN_FIRM_IDS=rmp-plumbing with
QUERY_LIKE=hvac-houston-77002-t2 asks each agent once.
Keys are never printed.
"""
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import meta_access  # noqa: E402
import openai_shopping_query as Q  # noqa: E402  (providers, calls and the web-search turn live there)

AGENT_PROVIDER = {"openai-api": "openai", "meta-api": "meta"}

OUTLIERS_SQL = r"""
with latest as (
  select distinct on (query_id) run_id, query_id from agent_runs
  where split_part(run_id, '__', 1) = %(agent)s and query_id like %(like)s
  order by query_id, checked_at desc),
pool as (select distinct firm_id from audit_summary
         where spec_version = '2.14' and query_id like %(like)s and grade is not null),
fn as (select f.firm_id, lower(regexp_replace(replace(f.name, '&', 'and'), '[^A-Za-z0-9]', '', 'g')) k
       from firms f join pool using (firm_id)),
allmen as (
  select l.run_id, l.query_id, m.name_as_given, m.agent_rank,
         coalesce(m.firm_id, (select min(fn.firm_id) from fn
                              where fn.k = lower(regexp_replace(replace(m.name_as_given, '&', 'and'), '[^A-Za-z0-9]', '', 'g')))) fid
  from latest l join agent_run_firms m using (run_id)
  where coalesce(m.turn, 0) = 0),
men as (select * from allmen where agent_rank is not null),
sz as (select run_id, max(agent_rank) n from men group by 1),
pts as (select firm_id, avg(total_points) p, bool_or(no_readable_website or identity_not_confirmed) cap
        from audit_summary where spec_version = '2.14' and current_official and grade is not null
          and query_id like %(like)s group by 1),
g as (
  select m.run_id, m.query_id, m.name_as_given, m.agent_rank, sz.n,
         case when pts.p is null then null when pts.cap then 'D' when pts.p >= 65 then 'A'
              when pts.p >= 50 then 'B' when pts.p >= 30 then 'C' else 'D' end grade
  from men m join sz using (run_id) left join pts on pts.firm_id = m.fid),
ab as (select pts.firm_id, f.name from pts join firms f using (firm_id)
       where not pts.cap and pts.p >= 50 and coalesce(f.service_type, 'not_set') <> 'commercial'
         and (f.address is null or f.address !~ '\m\d{5}\M' or f.address ~ '\m77[0-5]\d\d\M')),
missing as (
  select l.run_id, l.query_id, ab.name name_as_given, null::int agent_rank, sz.n, 'not named'::text grade
  from latest l join sz using (run_id) cross join ab
  where not exists (select 1 from allmen m where m.run_id = l.run_id and m.fid = ab.firm_id))
select * from (
  select run_id, query_id, name_as_given, agent_rank, n, grade from g
  where (grade in ('A', 'B') and ((n > 10 and agent_rank > 10) or (n <= 10 and agent_rank > n / 2.0)))
     or (grade in ('C', 'D') and agent_rank <= 5)
     or grade is null
  union all
  select run_id, query_id, name_as_given, agent_rank, n, grade from missing) o
order by query_id, agent_rank nulls last, name_as_given
"""

# RUN_FIRM_IDS: the given firms on each latest run that has no mention linked to them.
FIRMS_SQL = r"""
with latest as (
  select distinct on (query_id) run_id, query_id from agent_runs
  where split_part(run_id, '__', 1) = %(agent)s and query_id like %(like)s
  order by query_id, checked_at desc)
select l.run_id, l.query_id, f.name, null::int, null::int, 'not named'::text
from latest l cross join firms f
where f.firm_id = any(%(ids)s)
  and not exists (select 1 from agent_run_firms m where m.run_id = l.run_id and m.firm_id = f.firm_id)
order by l.query_id, f.name
"""


def stored_location(loc):
    """The user_location the run was asked with (staging.api_returns.location), or None when it had none."""
    return dict(loc) if loc and loc.get("type") not in (None, "none") else None


def question(name, rank, n, grade):
    if grade == "not named":
        return "What made %s not appear on your list?" % name
    if grade in ("A", "B"):
        if n > 10:
            return "What made %s rank lower than the top 10?" % name
        return "What made %s rank lower than the top half of your list?" % name
    if grade in ("C", "D"):
        return "What made %s rank in your top 5?" % name
    return "What made %s rank #%d on your list?" % (name, rank)


def history_for(cur, run_id):
    """The conversation so far, for providers that refuse previous_response_id."""
    cur.execute("select prompt, output_text from staging.api_returns where run_id = %s and error is null "
                "order by turn", (run_id,))
    hist = []
    for prompt, out in cur.fetchall():
        hist += [{"role": "user", "content": prompt}, {"role": "assistant", "content": out or ""}]
    return hist


def main():
    from db import connect
    dry = os.environ.get("DRY_RUN") == "1"
    like = os.environ.get("QUERY_LIKE", "hvac-houston-77002-%")
    agents = [a.strip() for a in os.environ.get("AGENTS", "openai-api,meta-api").split(",") if a.strip()]
    ids = [x.strip() for x in os.environ.get("RUN_FIRM_IDS", "").split(",") if x.strip()]
    failures = asked = skipped = 0
    with connect() as con, con.cursor() as cur:
        for agent in agents:
            cfg = Q.PROVIDERS[AGENT_PROVIDER[agent]]
            if not dry and not os.environ.get(cfg["key"]):
                print("%s: %s not set, skipped" % (agent, cfg["key"]))
                continue
            if ids:
                cur.execute(FIRMS_SQL, {"agent": agent, "like": like, "ids": ids})
            else:
                cur.execute(OUTLIERS_SQL, {"agent": agent, "like": like})
            rows = cur.fetchall()
            print("%s: %d follow-up questions on its latest runs (%s)" % (agent, len(rows), "dry run" if dry else "asking"))
            if agent == "meta-api" and rows and not dry:
                meta_access.record(cfg, Q.call, con, "follow-up questions")
            for run_id, query_id, name, rank, n, grade in rows:
                text = question(name, rank, n, grade)
                cur.execute("select 1 from staging.api_returns where run_id = %s and prompt = %s and error is null",
                            (run_id, text))
                if cur.fetchone():
                    skipped += 1
                    print("  %s: already asked: %s" % (run_id, text))
                    continue
                if dry:
                    print("  %s %s (%s): %s" % (query_id, "#%d" % rank if rank else "-", grade or "no grade", text))
                    continue
                cur.execute("select turn, model, response->>'id', location from staging.api_returns "
                            "where run_id = %s and error is null order by turn desc limit 1", (run_id,))
                last = cur.fetchone()
                if not last:
                    print("  %s: no stored turns, skipped" % run_id)
                    continue
                turn, model, prev, use_location = last[0] + 1, last[1], last[2], stored_location(last[3])
                at = datetime.now(Q.CENTRAL).replace(microsecond=0)
                out, cites, resp, err = None, None, None, None
                try:
                    resp, use_location, _ = Q.ask(cfg, model, text, history_for(cur, run_id), prev, use_location)
                    out, cites = Q.text_and_citations(resp)
                except Exception as exc:  # noqa: BLE001 — record the failure and carry on
                    err = str(exc)[:1000]
                    failures += 1
                location = use_location or {"type": "none", "note": "none on this turn"}
                cur.execute(
                    "insert into staging.api_returns (run_id, agent, query_id, turn, requested_at, model, location, "
                    "prompt, output_text, citations, response, error) values (%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s::jsonb,%s::jsonb,%s) "
                    "on conflict (run_id, turn) do nothing",
                    (run_id, agent, query_id, turn, at.isoformat(), model, json.dumps(location), text, out,
                     json.dumps(cites), json.dumps(resp) if resp else None, err))
                con.commit()
                asked += 1
                print("  %s turn %d: %s -> %s" % (run_id, turn, text,
                                                  "ERROR " + err if err else "%d chars" % len(out or "")))
    print("done: %d asked, %d already asked, %d failures" % (asked, skipped, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
