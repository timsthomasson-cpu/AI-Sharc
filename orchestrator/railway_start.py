#!/usr/bin/env python3
"""Railway entry point for the AI-Sharc harness service.

With no RUN_QUERY_ID set, it runs a self-check and exits:
  - which settings are present (names only; no value is ever printed),
  - the database connection (test database) and the two load functions,
  - one Brave search, if BRAVE_SEARCH_API_KEY is set,
  - one Census 2020 population read (ZCTA 77002), if CENSUS_API_KEY is set,
  - one OpenAI API call that lists the models the key can use, if OPENAI_API_KEY is set (no tokens used),
  - one Meta Model API call that lists the models the key can use, if META_MODEL_API_KEY is set (no tokens used),
  - Chromium starts and renders a page.

With RUN_TASK=openai_shopping_query, it runs the Prompt v1 shopping queries through the OpenAI API
(orchestrator/openai_shopping_query.py) and stores the answers in staging.api_returns.
With RUN_TASK=meta_shopping_query, it does the same through the Meta Model API (agent prefix meta-api).

With RUN_TASK=firm_lookup, it looks up agent-named firms that have no website, phone or Google place ID
(orchestrator/firm_lookup.py, Tim's rule of 2026-11-29).

With RUN_TASK=website_search, it searches the web (Brave) for the websites of firms that have none, or whose
website is parked, wrong content, dead, suspended or a directory page, and marks records that are directory
listings, not firms (orchestrator/website_search.py, Spec v2.30; RUN_FIRM_IDS limits it; DRY_RUN=1 writes nothing).
With RUN_TASK=website_search_ai, a TEST of OpenAI's web search for the same firms (orchestrator/website_search_ai.py,
Tim 2026-12-20): it writes nothing and prints one AI-RESULT line per firm.

With RUN_TASK=outlier_followups, it asks the outlier questions (Prompt v1, Observation Design 2.11) on the
latest OpenAI API and Meta Model API runs and stores each reply as the run's next turn in staging.api_returns
(orchestrator/outlier_followups.py; AGENTS and DRY_RUN=1 supported).

With RUN_TASK=register_build and REGISTER_COUNTIES, it builds the firm list for those counties from the state licence
register (Spec v2.36 amendment 5).
With RUN_TASK=report_google and RUN_QUERY_ID, it reads the Google rating and review count of that query's firms
with a confirmed Google listing into a hand-off table for a report build (Spec v2.36 amendment 4).
With RUN_TASK=yelp_trial, it looks up a few Houston firms through the Yelp Places API and prints
the outcomes (orchestrator/yelp_trial.py; RUN_TRIAL_LIMIT, default 3; nothing is written to the database).

With RUN_TASK=area_read and RUN_QUERY_ID, it reads the places the websites of that query's firms name, without
auditing them (Spec v2.24 s.13; orchestrator/area_read.py): firm_registry -> area_read -> site_extractions.
Firms with a place record newer than 14 days are skipped unless RUN_FIRM_IDS names them.

RUN_SCOPE=all_audited audits every pilot firm (also those already audited under any task of the same town
and ZIP), and RUN_BATCH=k/n runs one slice of the list; RUN_FIRM_IDS, when set, overrides both.

With RUN_QUERY_ID set (e.g. hvac-houston-77002-t2), it audits that query, only when the query is a pilot
query (PILOT_QUERY_PREFIXES, default hvac-houston-77002), with Yelp read through the Yelp Places API (RUN_FIRM_IDS, comma separated,
limits it to those firms):
firm_registry -> run_query -> load_results audits. Output goes to RUNS_DIR (default /data/runs,
a Railway volume if one is mounted; otherwise /tmp/runs, which is lost when the job ends).
"""
import os
import subprocess
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "harness"))

SETTINGS = ["DATABASE_URL", "BRAVE_SEARCH_API_KEY", "GOOGLE_PLACES_API_KEY", "META_MODEL_API_KEY", "CENSUS_API_KEY", "OPENAI_API_KEY", "YELP_API_KEY"]


def check(label, fn):
    try:
        print("OK    %s: %s" % (label, fn()))
        return True
    except (Exception, SystemExit) as exc:  # noqa: BLE001 — report every check, never stop at the first
        msg = str(exc).splitlines()[0][:200] if str(exc) else type(exc).__name__
        print("FAIL  %s: %s" % (label, msg))
        return False


def db_check():
    from db import connect
    with connect() as con, con.cursor() as cur:
        cur.execute("select count(*) from public.firms")
        firms = cur.fetchone()[0]
        cur.execute("select count(*) from pg_proc where proname in ('load_audit_bundle','load_observation_bundle')")
        fns = cur.fetchone()[0]
    if fns != 2:
        raise RuntimeError("load functions missing (%d of 2)" % fns)
    return "%d firms in the central firm list; both load functions present" % firms


def search_check():
    from aisharc_harness.evidence import search
    top = search.search_top("Manny's AC & Heating Services Pasadena TX")
    if not top:
        raise RuntimeError("no results (check the key or the Brave plan)")
    return "%d results" % len(top)


def census_check():
    """Read the 2020 Census total population for ZCTA 77002 (Decennial DHC, P1_001N).
    The key is sent to api.census.gov only and is never printed."""
    import json
    import urllib.parse
    import urllib.request
    qs = urllib.parse.urlencode({"get": "P1_001N", "for": "zip code tabulation area:77002",
                                 "key": os.environ["CENSUS_API_KEY"]})
    with urllib.request.urlopen("https://api.census.gov/data/2020/dec/dhc?" + qs, timeout=30) as resp:
        body = resp.read().decode("utf-8", "replace")
    try:
        rows = json.loads(body)
    except ValueError:
        # An invalid key returns an HTML page, not JSON.
        raise RuntimeError("not JSON (the key may be invalid or not yet activated)")
    return "ZCTA 77002 population (2020 Census) = %s" % rows[1][0]


def openai_check():
    """List the models the OpenAI key can use. Costs nothing; the key is never printed."""
    import json
    import urllib.error
    import urllib.request
    req = urllib.request.Request("https://api.openai.com/v1/models",
                                 headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            ids = [m.get("id", "") for m in json.loads(resp.read().decode("utf-8")).get("data", [])]
    except urllib.error.HTTPError as exc:
        raise RuntimeError("HTTP %d from OpenAI (401 = key not valid)" % exc.code)
    gpt = sorted(i for i in ids if i.startswith(("gpt-", "o")))
    return "%d models available; GPT models include %s" % (len(ids), ", ".join(gpt[-5:]) or "none")


def meta_check():
    """List the models the Meta Model API key can use (GET /v1/models). Costs nothing; the key is never printed.
    model_not_found on a run means the key's team cannot use that model; this shows what it can use."""
    import json
    import urllib.error
    import urllib.request
    req = urllib.request.Request("https://api.meta.ai/v1/models",
                                 headers={"Authorization": "Bearer " + os.environ["META_MODEL_API_KEY"]})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            ids = sorted(m.get("id", "") for m in json.loads(resp.read().decode("utf-8")).get("data", []))
    except urllib.error.HTTPError as exc:
        raise RuntimeError("HTTP %d from Meta (401 = key not valid)" % exc.code)
    muse = [i for i in ids if "muse-spark" in i]
    if not muse:
        raise RuntimeError("no Muse Spark model available to this key; models: %s" % (", ".join(ids) or "none"))
    return "%d models available: %s" % (len(ids), ", ".join(ids))


def chromium_check():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_content("<title>ok</title>")
        title = page.title()
        browser.close()
    return "rendered a page (title %r)" % title


def self_check():
    print("AI Sharc harness self-check, %s" % datetime.now().isoformat(timespec="seconds"))
    for name in SETTINGS:
        print("%-5s %s %s" % ("OK" if os.environ.get(name) else "MISS", name, "set" if os.environ.get(name) else "not set"))
    results = [check("database", db_check), check("Chromium", chromium_check)]
    if os.environ.get("BRAVE_SEARCH_API_KEY"):
        results.append(check("Brave search", search_check))
    if os.environ.get("CENSUS_API_KEY"):
        results.append(check("Census API", census_check))
    if os.environ.get("OPENAI_API_KEY"):
        results.append(check("OpenAI API", openai_check))
    if os.environ.get("META_MODEL_API_KEY"):
        results.append(check("Meta Model API", meta_check))
    print("self-check %s" % ("passed" if all(results) else "FAILED"))
    return 0 if all(results) else 1


# Pilot query IDs (prefixes) whose audits use the Yelp Places API (Tim, 2026-12-09: audits run only
# for pilot firms, to limit Yelp usage). PILOT_QUERY_PREFIXES overrides the default, comma separated.
DEFAULT_PILOT_PREFIXES = "hvac-houston-77002"


def is_pilot(query_id):
    prefixes = [p.strip() for p in (os.environ.get("PILOT_QUERY_PREFIXES") or DEFAULT_PILOT_PREFIXES).split(",")
                if p.strip()]
    return any(query_id.startswith(p) for p in prefixes)


def run(query_id):
    if not is_pilot(query_id):
        print("%s is not a pilot query (PILOT_QUERY_PREFIXES); audits run only for pilot firms" % query_id)
        return 2
    os.environ["YELP_API_ENABLED"] = "1"
    print("pilot query %s: Yelp read through the Yelp Places API%s"
          % (query_id, "" if os.environ.get("YELP_API_KEY") else " (YELP_API_KEY not set: web-search route)"))
    runs = os.environ.get("RUNS_DIR") or ("/data/runs" if os.path.isdir("/data") else "/tmp/runs")
    out_dir = os.path.join(runs, "%s-%s" % (datetime.now().strftime("%Y-%m-%d"), query_id))
    os.makedirs(out_dir, exist_ok=True)
    registry = os.path.join(out_dir, "firms-%s.json" % query_id)
    py = sys.executable
    ids = os.environ.get("RUN_FIRM_IDS", "").strip()
    scope = os.environ.get("RUN_SCOPE", "").strip()      # all_audited: every pilot firm (Tim, 2026-12-09)
    batch = os.environ.get("RUN_BATCH", "").strip()      # k/n
    steps = [[py, os.path.join(HERE, "firm_registry.py"), "--query-id", query_id, "--out", registry]
             + (["--firm-ids", ids] if ids else [])
             + (["--scope", scope] if scope and not ids else [])
             + (["--batch", batch] if batch and not ids else []),
             [py, os.path.join(HERE, "run_query.py"), "--registry", registry, "--out-dir", out_dir, "--resume"],
             # Spec v2.35 amendment (Tim 2026-12-22): a sharp drop against the last audit is re-read first.
             [py, os.path.join(HERE, "recheck_drops.py"), "--registry", registry, "--out-dir", out_dir,
              "--query-id", query_id],
             [py, os.path.join(HERE, "load_results.py"), "audits", out_dir]]
    for step in steps:
        print("running: %s" % " ".join(os.path.basename(s) if s.startswith("/") else s for s in step[1:]))
        code = subprocess.call(step, cwd=HERE)
        if code != 0:
            print("step failed with exit code %d" % code)
            return code
    return 0



def area_read(query_id):
    """Spec v2.24 s.13: read the places the websites of a query's firms name, without auditing them.
    RUN_FIRM_IDS reads those firms whatever the age of their record; otherwise RUN_SCOPE and RUN_BATCH
    pick the firms as for an audit run, and firms with a place record newer than 14 days are skipped."""
    if not query_id:
        print("area_read needs RUN_QUERY_ID (for example hvac-houston-77002-t2)")
        return 2
    py = sys.executable
    stamp = time.strftime("%Y-%m-%d-%H%M")
    runs = os.environ.get("RUNS_DIR") or ("/data/runs" if os.path.isdir("/data") else "/tmp/runs")
    out_dir = os.path.join(runs, "area-read-%s-%s" % (stamp, query_id))
    os.makedirs(out_dir, exist_ok=True)
    registry = os.path.join(out_dir, "firms-%s.json" % query_id)
    ids = os.environ.get("RUN_FIRM_IDS", "").strip()
    scope = os.environ.get("RUN_SCOPE", "").strip()
    batch = os.environ.get("RUN_BATCH", "").strip()
    steps = [[py, os.path.join(HERE, "firm_registry.py"), "--query-id", query_id, "--out", registry]
             + (["--firm-ids", ids] if ids else [])
             + (["--scope", scope] if scope and not ids else [])
             + (["--batch", batch] if batch and not ids else []),
             [py, os.path.join(HERE, "area_read.py"), "--registry", registry, "--out-dir", out_dir]
             + (["--force"] if ids else [])]
    for step in steps:
        print("running: %s" % " ".join(os.path.basename(s) if s.startswith("/") else s for s in step[1:]))
        code = subprocess.call(step, cwd=HERE)
        if code != 0:
            print("step failed with exit code %d" % code)
            return code
    return 0


if __name__ == "__main__":
    task = os.environ.get("RUN_TASK", "").strip()
    if task in ("openai_shopping_query", "meta_shopping_query"):
        if task == "meta_shopping_query":
            os.environ["PROVIDER"] = "meta"
        import openai_shopping_query
        sys.exit(openai_shopping_query.main())
    if task == "meta_access_check":
        import meta_access
        sys.exit(meta_access.main())
    if task == "firm_lookup":
        import firm_lookup
        sys.exit(firm_lookup.main())
    if task == "website_search_google":
        import website_search_google
        sys.exit(website_search_google.main())
    if task == "match_recheck":
        import match_recheck
        sys.exit(match_recheck.main())
    if task == "website_search_ai":
        import website_search_ai
        sys.exit(website_search_ai.main())
    if task == "website_search":
        import website_search
        sys.exit(website_search.main())
    if task == "website_recheck":
        import website_search
        sys.exit(website_search.recheck_main())
    if task == "outlier_followups":
        import outlier_followups
        sys.exit(outlier_followups.main())
    if task == "yelp_trial":
        import yelp_trial
        sys.exit(yelp_trial.main())
    if task == "register_build":
        import register_build
        sys.exit(register_build.main())
    if task == "home_area_audit":
        import home_area
        sys.exit(home_area.main())
    if task == "not_readable_retry":
        import home_area
        sys.exit(home_area.retry_main())
    if task == "register_cleanup":
        import register_build
        sys.exit(register_build.cleanup())
    if task == "report_google":
        import report_google
        sys.exit(report_google.main())
    if task == "reader_trial":
        import reader_trial
        sys.exit(reader_trial.main())
    if task == "area_read":
        sys.exit(area_read(os.environ.get("RUN_QUERY_ID", "").strip()))
    qid = os.environ.get("RUN_QUERY_ID", "").strip()
    sys.exit(run(qid) if qid else self_check())
