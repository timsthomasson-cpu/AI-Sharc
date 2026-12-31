-- Spec v2.36 amendment 5 (Tim, 2026-12-31): a licence from the state register whose Google listing cannot be found
-- is kept as a firm record with firm_status 'register only' (searchable on the website, not graded, not compared
-- with the shopping agents). Written by orchestrator/register_build.py (RUN_TASK=register_build). Test database.
alter table public.firms drop constraint if exists firms_firm_status_check;
alter table public.firms add constraint firms_firm_status_check
  check (firm_status = any (array['in business','temporarily closed','permanently closed','directory listing','register only']));
