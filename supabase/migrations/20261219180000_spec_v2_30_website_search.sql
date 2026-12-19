-- Spec v2.30 (draft 2026-12-19): website search with Brave, and directory listings taken off the firm list.
-- Test database only (Test AI Sharc Orchestrator). Nothing is deleted.

alter table public.firms drop constraint if exists firms_firm_status_check;
alter table public.firms add constraint firms_firm_status_check
  check (firm_status = any (array['in business', 'temporarily closed', 'permanently closed', 'directory listing']));

create table if not exists public.website_searches (
  id bigserial primary key,
  firm_id text not null references public.firms(firm_id),
  searched_at timestamptz not null default now(),
  reason text,                 -- why the firm was searched
  outcome text not null,       -- website found / no own website found / held by another firm / same firm as X
  website_found text,
  method text,                 -- phone / name and area
  why text,
  queries jsonb,               -- [{q, results}]
  tried jsonb,                 -- [{url, final_url, accepted, why}]
  directory_listings jsonb,    -- [{url, title}] directory pages naming the firm or showing its phone
  directory_rule text,         -- generic name / shared lead number, when the record is a directory listing
  spec_version text default '2.30'
);
create index if not exists website_searches_firm on public.website_searches (firm_id, searched_at desc);
alter table public.website_searches enable row level security;
