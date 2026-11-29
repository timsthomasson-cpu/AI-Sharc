# AI Sharc audit database

Migrations for the Supabase Postgres audit database (Spec v2.14 §13; Licensed Home Trade Field Mapping Rev 14, Rev 15 to follow).

Note (2026-11-21): `20261121120000_central_firm_list.sql` records the firm-list changes applied to the test database that day (Field Mapping Rev 11–13), and `20261121150000_loaders_spec_v2_12.sql` updates both load functions to Spec v2.12 §13 (verification status; agent mentions linked by a person's match or the ladder, name-only matches queued, unmatched mentions added as agent-named firms). Both are applied to the test database only.

Note (2026-11-28): `20261128120000_spec_v2_14_scoring_service_type.sql` brings the database to Spec v2.14 — `firms.service_type` (residential / commercial / both / not_set, default not_set), the audit run fields `no_readable_website`, `access_reason` and `identity_not_confirmed`, 48 audit rows, the loader's row counts by spec_version, and an `audit_summary` with no Grade F. **Not applied to any database yet** (checked only on a throwaway local Postgres 16): apply it to the test project first.

| Project | Role | Status |
|---|---|---|
| Test AI Sharc Orchestrator (us-west-2) | Test | Spec v2.14 migration (20261128120000) applied 2026-11-28 by Tim in the SQL Editor — not recorded in supabase_migrations; 7,534 firms converted from 'not set' to not_set, 44 earlier audits now historical (no grade, no rank), loader checked. Earlier: Migrations applied 2026-11-20; Houston 2026-11-19 harness run (44 audits) and the 3 Meta AI Shopping Query Return runs loaded |
| AI Sharc Orchestrator East (us-east-1) | Live | Empty — apply these migrations only after the test checks out |

## What is built

- `firms`, `audits`, `audit_rows`, `audit_measurements` (empty), `delivery_checks`
- `audit_summary` view — total points, passed Items, High issues, grade and eligible rank are derived here, never loaded. From the v2.14 migration: grade A 65+, B 50–64, C 30–49, D below 30, and D whatever the points for No readable website or identity not confirmed (with `flags`); no F; an unverified audit has no grade and no rank; historical (spec 2.1–2.6) audits are test data, never graded or ranked; commercial-only firms are not ranked.
- `load_audit_bundle(jsonb)` — loader entry point (service role only). Skips a file whose sha256 is already loaded, rejects a file whose checked_at does not match the filename timestamp or whose rows do not reconcile — 48 (7/27/14) for spec_version 2.14, 36 (7/21/8) for the historical 2.1–2.6 — or whose spec_version is any other; one bad audit does not stop the rest.

- `agent_runs`, `agent_run_firms`, `agent_observation_rows`, `observation_reason_codes` and `load_observation_bundle(jsonb)`: built in the test project on Tim's instruction, 2026-11-20. Field Mapping Rev 10 recorded them as built in the test project.

## Not built

`queries` (still documentation only in Field Mapping Rev 13).

## Loading a run

```
python3 loader/build_bundle.py <run_folder> bundle.json   # validates and writes the bundle
-- then, as the service role:
select public.load_audit_bundle('<bundle.json contents>'::jsonb);
```

`<run_folder>` must hold each audit's `__audit-data.json`, `__summary.json` and `__delivery-check.json`.

Shopping Query Return workbooks: `python3 loader/build_observation_bundle.py <run_folder> obs.json`, then `select public.load_observation_bundle('<obs.json contents>'::jsonb);`.
