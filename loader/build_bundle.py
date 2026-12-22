#!/usr/bin/env python3
"""Validate harness audit files and build a load bundle for public.load_audit_bundle().

Usage: build_bundle.py <run_dir> <out.json>
  <run_dir> holds, per audit, <prefix>__audit-data.json, __summary.json and __delivery-check.json
  (any folder layout; files are found by name).

Checks (Spec v2.21 §13): filename pattern, query_id pattern, checked_at ISO 8601 with seconds and
offset equal to the filename timestamp, vendor/product/spec_version present, the row counts for the
file's spec_version, controlled vocabulary, a source URL on every Item row except Not accessible /
Not completed.
  * spec_version '2.35' (new audits, Spec v2.35) and '2.29' (Spec v2.29 to v2.34): 57 rows (7 Category result / 31 Item / 19 Ranking
    Suggestion; C1.2 is S18).
  * spec_version '2.25' (Spec v2.25): 57 rows (7 Category result / 32 Item / 18 Ranking
    Suggestion; six new Items, points allocation v5); Item rows may carry Gap side / Gap reason (§4.3 rule
    2b) and the run block strong_listing (§5).
  * spec_version '2.21' (Spec v2.21 to v2.24): 51 rows (7 Category result / 26 Item / 18 Ranking
    Suggestion; S17 Facebook pages added). spec_version '2.19' (audits under v2.19 and v2.20, graded
    and ranked until the firm is re-audited): 50 rows (7 Category result / 26 Item / 17 Ranking
    Suggestion; C1.3 retired). spec_version '2.15' (audits run under v2.15 to v2.18, still graded and
    ranked until the firm is re-audited under v2.19): 51 rows (7 Category result / 27 Item / 17 Ranking
    Suggestion, S14-S16 added); spec_version '2.14' (audits run under v2.14, still graded and ranked
    until the firm is re-audited): 48 rows (7 / 27 / 14). For all of these, the run block carries no_readable_website (boolean), access_reason (the Inability to Access
    Website Reason when no_readable_website is true, otherwise null) and identity_not_confirmed
    (boolean).
  * spec_version '2.1' to '2.6' (historical test data, Spec §13): 36 rows (7/21/8), accepted as
    before; they are marked historical in the bundle and are never graded or ranked.
  * any other spec_version is rejected (its row counts are not defined).
  * Official audit (Spec v2.14 §13, Tim 2026-11-28): agent audits are retired. A spec_version '2.14'
    audit must be the harness audit (vendor AI Sharc, product harness); a 2.14 audit naming any other
    agent is rejected. Historical 2.1-2.6 audits keep whatever vendor/product they carry. The loader
    never builds an official audit: the database derives it (public.official_audits, the latest
    complete harness audit per firm, query and evidence date; no majority with agent audits).
A file that fails any check is rejected and reported; it is not put in the bundle.
"""
import hashlib, json, pathlib, re, sys

PAT = re.compile(r'^([a-z0-9-]+)__([a-z]+-[a-z0-9]+-\d{5}-t[123])__([a-z0-9-]+)-([a-z0-9-]+)__(\d{8}T\d{6}[+-]\d{4})__audit-data\.json$')
ISO = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$')
ITEM = {"Pass", "Pass with warning", "Missing", "Conflict", "Not accessible", "Not completed"}
RS = {"Observed", "Recommendation", "Not checked", "Complete", "Suggested"}
COLS = [("seq_no", "#"), ("stage", "Stage"), ("row_type", "Row type"), ("category_or_gate", "Report Card Category / Gate"),
        ("item", "Item"), ("result", "Item result"), ("source_url", "Source URL"), ("evidence_note", "Evidence note"),
        ("why_it_matters", "Why it matters"), ("website_change", "Website change"), ("listing_change", "Listing change"),
        ("operational_change", "Operational change"), ("fix_priority", "Fix priority"), ("counts_toward", "Counts toward"),
        ("populates", "Populates"), ("gap_side", "Gap side"), ("gap_reason", "Gap reason")]
TRADES = {"hvac": "HVAC", "plumbing": "Plumbing", "electrical": "Electrical", "roofing": "Roofing"}

CURRENT_VERSION = "2.36"
# Graded (non-historical) versions: v2.14 audits stay graded and ranked, without the v2.15 area cap,
# until the firm is re-audited under v2.15 (Spec v2.15 §13); v2.15 audits stay graded on points
# allocation v3 until the firm is re-audited under v2.19 (Spec v2.19 §13); v2.19 audits (no S17 row,
# same points) stay graded until the firm is re-audited under v2.21 (Spec v2.21 §13).
GRADED_VERSIONS = ("2.14", "2.15", "2.19", "2.21", "2.25", "2.29", "2.35", "2.36")
HISTORICAL_VERSIONS = ("2.1", "2.2", "2.3", "2.4", "2.5", "2.6")
ROW_COUNTS = {"2.36": (57, {"Category result": 7, "Item": 31, "Ranking Suggestion": 19}),
              "2.35": (57, {"Category result": 7, "Item": 31, "Ranking Suggestion": 19}),
              "2.29": (57, {"Category result": 7, "Item": 31, "Ranking Suggestion": 19}),
              "2.25": (57, {"Category result": 7, "Item": 32, "Ranking Suggestion": 18}),
              "2.21": (51, {"Category result": 7, "Item": 26, "Ranking Suggestion": 18}),
              "2.19": (50, {"Category result": 7, "Item": 26, "Ranking Suggestion": 17}),
              "2.15": (51, {"Category result": 7, "Item": 27, "Ranking Suggestion": 17}),
              "2.14": (48, {"Category result": 7, "Item": 27, "Ranking Suggestion": 14})}
ROW_COUNTS.update({v: (36, {"Category result": 7, "Item": 21, "Ranking Suggestion": 8}) for v in HISTORICAL_VERSIONS})
# Inability to Access Website Reasons that put a firm under the No readable website rule (Spec v2.14 §5).
NO_READABLE_WEBSITE_REASONS = {"NO-WEBSITE", "CERT-INVALID", "PARKED", "DEAD", "SUSPENDED", "WRONG-CONTENT",
                               "BLOCKED", "JS-ONLY"}
SERVICE_TYPES = {"residential", "commercial", "both", "not_set"}
# Spec v2.14 §13: the official audit is the harness audit run by Claude; agent audits are retired.
HARNESS_VENDOR, HARNESS_PRODUCT = "AI Sharc", "harness"


def compact(ts):
    return ts[:10].replace('-', '') + 'T' + ts[11:19].replace(':', '') + ts[19:].replace(':', '')


def check_run_v214(r):
    """The Spec v2.14 §13 run-block fields."""
    p = []
    if (str(r.get("vendor") or "").strip().lower() != HARNESS_VENDOR.lower()
            or str(r.get("product") or "").strip().lower() != HARNESS_PRODUCT.lower()):
        p.append(f"vendor/product {r.get('vendor')!r}/{r.get('product')!r} not accepted for spec_version {r.get('spec_version')}: "
                 f"agent audits are retired (Spec v2.14 §13); a 2.14 audit is the harness audit "
                 f"({HARNESS_VENDOR} / {HARNESS_PRODUCT})")
    for k in ("no_readable_website", "identity_not_confirmed"):
        if not isinstance(r.get(k), bool):
            p.append(f"run.{k} missing or not a boolean")
    if "access_reason" not in r:
        p.append("run.access_reason missing (null when no_readable_website is false)")
    elif r.get("no_readable_website") is True and r.get("access_reason") not in NO_READABLE_WEBSITE_REASONS:
        p.append(f"run.access_reason {r.get('access_reason')!r} is not a firm-side Inability to Access Website "
                 f"Reason, but no_readable_website is true")
    elif r.get("no_readable_website") is False and r.get("access_reason") is not None:
        p.append(f"run.access_reason {r.get('access_reason')!r} given but no_readable_website is false")
    st = r.get("service_type")
    if st is not None and st not in SERVICE_TYPES:
        p.append(f"run.service_type {st!r} not one of {sorted(SERVICE_TYPES)}")
    return p


# Spec v2.17 s.4.3 rule 2: an Item the audit could not read is recorded as Missing, its note starting
# with this prefix. Such a row has no source URL, as a Not accessible row had none before v2.17. So has a
# website Item of a firm with no readable website (run.no_readable_website).
NOT_READ_PREFIX = "Not read (recorded as Missing, Spec v2.17)"


def missing_without_source_ok(res, row, run):
    if res != "Missing":
        return False
    return str(row.get("Evidence note") or "").startswith(NOT_READ_PREFIX) or bool(run.get("no_readable_website"))


def check(path, d):
    p, m = [], PAT.match(path.name)
    if not m:
        return ["filename does not match <firm_id>__<query_id>__<vendor>-<product>__<ts>__audit-data.json"]
    r = d.get("run", {})
    for k in ("vendor", "product", "spec_version", "checked_at", "firm_id", "query_id"):
        if not str(r.get(k) or "").strip():
            p.append(f"run.{k} missing or empty")
    ca = str(r.get("checked_at") or "")
    if not ISO.match(ca):
        p.append(f"checked_at not ISO 8601 with seconds and offset: {ca!r}")
    elif compact(ca) != m.group(5):
        p.append(f"checked_at {ca} does not match filename timestamp {m.group(5)}")
    if r.get("firm_id") != m.group(1): p.append("run.firm_id differs from filename")
    if r.get("query_id") != m.group(2): p.append("run.query_id differs from filename")
    version = str(r.get("spec_version") or "").strip()
    if version and version not in ROW_COUNTS:
        p.append(f"spec_version {version!r} not accepted (current {CURRENT_VERSION}; historical "
                 f"{', '.join(HISTORICAL_VERSIONS)})")
    if version in GRADED_VERSIONS:
        p.extend(check_run_v214(r))
    rows = d.get("rows", [])
    n = {t: sum(1 for x in rows if x.get("Row type") == t) for t in ("Category result", "Item", "Ranking Suggestion")}
    if version in ROW_COUNTS:
        total, want = ROW_COUNTS[version]
        if len(rows) != total or n != want:
            p.append(f"row counts {len(rows)} {n}, expected {total} "
                     f"({want['Category result']}/{want['Item']}/{want['Ranking Suggestion']}) for spec_version {version}")
    for x in rows:
        t, res = x.get("Row type"), x.get("Item result")
        if t == "Item":
            if res not in ITEM: p.append(f"row {x.get('#')}: Item result {res!r} not allowed")
            elif res not in ("Not accessible", "Not completed") and not str(x.get("Source URL") or "").strip("—- ") \
                    and not missing_without_source_ok(res, x, r):
                p.append(f"row {x.get('#')}: {res} with no source URL")
        elif t == "Ranking Suggestion" and res not in RS:
            p.append(f"row {x.get('#')}: Ranking Suggestion result {res!r} not allowed")
        elif t == "Category result" and not re.match(r'^\d+ of \d+ points$', str(res)):
            p.append(f"row {x.get('#')}: Category result {res!r} not 'N of M points'")
    return p


def main(run_dir, out):
    run_dir, audits, rejected = pathlib.Path(run_dir), [], []
    for f in sorted(run_dir.rglob("*__audit-data.json")):
        raw = f.read_bytes()
        d = json.loads(raw)
        probs = check(f, d)
        prefix = f.name[: -len("__audit-data.json")]
        summ = next(f.parent.glob(prefix + "__summary.json"), None) or next(run_dir.rglob(prefix + "__summary.json"), None)
        dc = next(f.parent.glob(prefix + "__delivery-check.json"), None) or next(run_dir.rglob(prefix + "__delivery-check.json"), None)
        if summ is None: probs.append("no matching __summary.json (website-access status)")
        if probs:
            rejected.append({"file": f.name, "problems": probs}); continue
        s = json.loads(summ.read_bytes())
        r = d["run"]
        current = r["spec_version"] in GRADED_VERSIONS
        audits.append({
            "file": f.name, "file_hash": hashlib.sha256(raw).hexdigest(),
            "firm": {"firm_id": r["firm_id"], "name": r["firm"], "primary_business_category": r.get("primary_business_category"),
                     "website_url": r.get("website"), "meta_place_id": r.get("meta_place_id"),
                     "google_place_id": r.get("google_place_id"),
                     "service_type": r.get("service_type") or "not_set",
                     "trade": TRADES.get(r["query_id"].split("-")[0])},
            "audit": {k: r.get(k) for k in ("run_id", "query", "town_zip", "query_id", "checked_at", "spec_version", "vendor",
                                            "product", "evidence_source", "primary_email", "primary_email_source",
                                            "website_home", "service_page", "harness")}
                     | {"website_unreadable": bool(s.get("website_unreadable")), "unverified": bool(s.get("unverified")),
                        "unverified_reason": s.get("unverified_reason") or None, "f_reason": s.get("f_reason") or None,
                        # Spec v2.14 §13 run-block fields (false / null on historical files).
                        "no_readable_website": bool(r.get("no_readable_website")) if current else False,
                        "access_reason": (r.get("access_reason") or None) if current else None,
                        "identity_not_confirmed": bool(r.get("identity_not_confirmed")) if current else False,
                        # Spec v2.25 §5: strong listing for a firm with no readable website (null otherwise).
                        "strong_listing": r.get("strong_listing") in (True, "yes"),
                        "strong_listing_platform": r.get("strong_listing_platform"),
                        "historical": not current},
            "rows": [{k: x.get(src) for k, src in COLS} for x in d["rows"]],
            "delivery_check": json.loads(dc.read_bytes()) if dc else None,
        })
    with open(out, "w") as fh:
        json.dump({"audits": audits}, fh, ensure_ascii=False)
    print(f"{len(audits)} audits bundled, {len(rejected)} rejected")
    for x in rejected: print("REJECTED", x["file"], "; ".join(x["problems"]))
    return {"audits": audits, "rejected": rejected}


if __name__ == "__main__":
    main(*sys.argv[1:3])
