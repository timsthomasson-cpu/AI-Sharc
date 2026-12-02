-- Shopping Query Prompt v1 revision 4 / Spec v2.16 §3 (approved by Tim 2026-12-01): the everyday-wording variants
-- run as tasks 4-6 of a query (t4 "near me", t5 area name, t6 town) beside tasks 1-3, which stay unchanged.
-- Shopping runs may carry t1-t6. Audits stay on t1-t3: firms named in t4-t6 are audited under task 2 of the
-- same town and ZIP, so audits_query_id_check is unchanged. Test database only.
alter table public.agent_runs drop constraint if exists agent_runs_query_id_check;
alter table public.agent_runs add constraint agent_runs_query_id_check
  check (query_id ~ '^[a-z]+-[a-z0-9]+-[0-9]{5}-t[1-6]$');

-- Added 2026-12-01 when the first variant runs were loaded: the task-number check also allows 4-6.
alter table public.agent_runs drop constraint if exists agent_runs_task_number_check;
alter table public.agent_runs add constraint agent_runs_task_number_check check (task_number between 1 and 6);
