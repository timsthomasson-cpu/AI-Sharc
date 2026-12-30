-- Spec v2.36 amendment 4 (Tim, 2026-12-30): hand-off table for Google rating and review count on a report.
-- Written by orchestrator/report_google.py (RUN_TASK=report_google), read once by the report build and then
-- emptied. Rows older than 24 hours are deleted each time the task starts. Test database only.
create table if not exists staging.report_google_live (
  query_id     text not null,
  firm_id      text not null,
  place_id     text not null,
  rating       numeric,
  review_count integer,
  read_at      timestamptz not null default now(),
  primary key (query_id, firm_id)
);
alter table staging.report_google_live enable row level security;
comment on table staging.report_google_live is
  'Transient: Google rating and review count read for a report build (Spec v2.36 amendment 4). Emptied by the build; never kept over 24 hours.';
