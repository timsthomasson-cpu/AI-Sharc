"""Record where a Meta Model API run connects from, and which models Meta lists for it.

Why: from 15 December 2026 the same key was listed 11 or 12 models on some server starts and none on others
(then every model answers 404 model_not_found). Meta support asked for the server's country. Each check stores the
server's public internet address, the country two public services give for it, and Meta's model list in
staging.meta_access_checks (test database), so a pattern by address or country can be seen.

Runs before every Meta shopping-query run and Meta follow-up run, or on its own with RUN_TASK=meta_access_check
(lists the models only; asks no question). A check never stops or changes the run it precedes.
Only the server's own address is recorded. Keys are never printed, stored or sent to the lookup services.
"""
import ipaddress
import json
import os
import socket
import urllib.parse
import urllib.request

IPINFO = "https://ipinfo.io/json"
TRACE = "https://www.cloudflare.com/cdn-cgi/trace"



def server_region():
    """Where this run starts from: the Railway region, or 'gcp:<job>' for the Google Cloud Run job."""
    if os.environ.get("RAILWAY_REPLICA_REGION"):
        return os.environ["RAILWAY_REPLICA_REGION"]
    if os.environ.get("CLOUD_RUN_JOB"):
        return "gcp:%s" % os.environ["CLOUD_RUN_JOB"]
    return None

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "curl/8", "Accept": "application/json, text/plain"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.read(20000).decode("utf-8", "replace")


def clean_ip(value):
    try:
        return str(ipaddress.ip_address(str(value).strip()))
    except ValueError:
        return None


def short(value, limit=120):
    return str(value).strip()[:limit] or None if value is not None else None


def outbound(get=fetch):
    """The server's public address and country, from two services; None for whatever could not be read."""
    out = dict.fromkeys(("ip", "country", "region", "city", "network", "ip_2", "country_2"))
    try:
        d = json.loads(get(IPINFO))
        out.update(ip=clean_ip(d.get("ip")), country=short(d.get("country"), 8), region=short(d.get("region")),
                   city=short(d.get("city")), network=short(d.get("org")))
    except Exception as exc:  # noqa: BLE001 — a lookup that fails is left empty
        print("meta access: ipinfo.io not read (%s)" % type(exc).__name__)
    try:
        d = dict(line.split("=", 1) for line in get(TRACE).splitlines() if "=" in line)
        out.update(ip_2=clean_ip(d.get("ip")), country_2=short(d.get("loc"), 8))
    except Exception as exc:  # noqa: BLE001
        print("meta access: cloudflare.com not read (%s)" % type(exc).__name__)
    return out


def api_address(api, connect=socket.create_connection):
    """The address of the Meta server this container reaches (IPv4 or IPv6), or None."""
    try:
        with connect((urllib.parse.urlparse(api).hostname, 443), 10) as s:
            return clean_ip(s.getpeername()[0])
    except OSError:
        return None


def models_listed(cfg, call):
    """(sorted model ids or None, error or None)."""
    try:
        return sorted(m["id"] for m in call(cfg, "GET", "/models").get("data", []) if m.get("id")), None
    except Exception as exc:  # noqa: BLE001 — the error is the finding
        return None, str(exc)[:300]


def record(cfg, call, con, purpose):
    """One check, stored and printed. Returns the row; never raises."""
    try:
        row = outbound()
        row["api_ip"] = api_address(cfg["api"])
        row["models"], row["error"] = models_listed(cfg, call)
        row.update(purpose=purpose, api_base=cfg["api"], server_region=server_region(),
                   deployment_id=os.environ.get("RAILWAY_DEPLOYMENT_ID") or os.environ.get("CLOUD_RUN_EXECUTION"))
        print("meta access: from %s (%s; second lookup %s %s), %s, to %s: %s" % (
            row["ip"], row["country"], row["ip_2"], row["country_2"], row["network"], row["api_ip"],
            "error " + row["error"] if row["error"] else "%d models listed" % len(row["models"])))
    except Exception as exc:  # noqa: BLE001
        print("meta access: check failed (%s)" % type(exc).__name__)
        return None
    cols = sorted(row)
    try:
        with con.cursor() as cur:
            cur.execute("insert into staging.meta_access_checks (%s) values (%s)" % (
                ", ".join(cols), ", ".join(["%s"] * len(cols))), [row[c] for c in cols])
        con.commit()
    except Exception as exc:  # noqa: BLE001 — for example before the table exists
        con.rollback()
        print("meta access: not stored (%s)" % type(exc).__name__)
    return row


def main():
    from db import connect
    import openai_shopping_query as Q
    with connect() as con:
        row = record(Q.config("meta"), Q.call, con, "check only")
    return 0 if row else 1
