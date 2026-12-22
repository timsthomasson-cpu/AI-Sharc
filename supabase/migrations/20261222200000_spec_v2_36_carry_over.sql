-- Spec v2.36 (approved by Tim 2026-12-22: "Yes on 4,5 and 6", the five recommendations of draft
-- claude/spec-v2.36-draft-cadence.md). Test database only.
-- Audits stamped '2.36' carry over the firm's last good reading of an Item AI Sharc could not check (s.4.3 rule 2c);
-- the carry-over is done by the harness, so the database only has to accept '2.36' and treat it as '2.35':
-- 1. audit_summary: '2.36' counts as a current version (57 rows, 7/31/19) and is scaled like '2.35'.
-- 2. The harness-only check and load_audit_bundle accept '2.36'.
-- No Item, point, band or row change.

-- 1. audit_summary ---------------------------------------------------------------------------------------------------------
do $$
declare d text; n0 int; n1 int;
begin
  d := pg_get_viewdef('public.audit_summary'::regclass, true);
  n0 := (length(d) - length(replace(d, '''2.35''::text]', ''))) / length('''2.35''::text]');
  d := replace(d, '''2.35''::text]', '''2.35''::text, ''2.36''::text]');
  d := replace(d, 'spec_version = ''2.35''::text', 'spec_version = ANY (ARRAY[''2.35''::text, ''2.36''::text])');
  n1 := (length(d) - length(replace(d, '''2.36''::text', ''))) / length('''2.36''::text');
  if n0 < 5 or n1 < n0 + 1 then
    raise exception 'audit_summary: v2.36 changes not applied (% arrays, % mentions)', n0, n1;
  end if;
  execute 'create or replace view public.audit_summary as ' || d;
end $$;

-- 2. Harness-only check and the loader ------------------------------------------------------------------------------------
alter table public.audits drop constraint if exists audits_v214_harness_only_check;
alter table public.audits add constraint audits_v214_harness_only_check check (
  spec_version <> all (array['2.14', '2.15', '2.19', '2.21', '2.25', '2.29', '2.35', '2.36'])
  or (lower(btrim(vendor)) = 'ai sharc' and lower(btrim(product)) = 'harness' and audit_role = 'raw'
      and consolidated_from = '[]'::jsonb));

do $$
declare d text;
begin
  d := pg_get_functiondef('public.load_audit_bundle(jsonb)'::regprocedure);
  d := replace(d, '''2.29'', ''2.35'')', '''2.29'', ''2.35'', ''2.36'')');
  d := replace(d, 'not accepted (2.35,', 'not accepted (2.36, 2.35,');
  if position('if ver in (''2.29'', ''2.35'', ''2.36'') then' in d) = 0
     or position('''2.25'', ''2.29'', ''2.35'', ''2.36'')' in d) = 0 then
    raise exception 'load_audit_bundle: 2.36 not added';
  end if;
  execute d;
end $$;
