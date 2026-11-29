-- Spec v2.14 (approved by Tim 2026-11-28): points allocation v3, 48 audit rows, no Grade F, the No readable website
-- and identity-not-confirmed caps, and the firm service type. NOT APPLIED to any database yet: apply to the test
-- project (Test AI Sharc Orchestrator) first, then to AI Sharc Orchestrator East only after the test checks out.
-- Earlier migrations are not edited.
--
-- 1. firms.service_type: residential / commercial / both / not_set (default not_set). Spec v2.14 §13: a firm recorded
--    as commercial only is left out of residential queries, audits and rankings, and stays in the list.
-- 2. audits: the v2.14 run-block fields no_readable_website, access_reason, identity_not_confirmed (Spec §13, §5, §6.6).
-- 3. audit_rows.seq_no: 1-48 (48 rows per v2.14 audit; 36 rows for the historical 2.1-2.6 audits).
-- 4. load_audit_bundle(): spec_version 2.14 must reconcile to 48 rows (7/27/14); spec_version 2.1-2.6 still loads with
--    36 rows (7/21/8) as historical test data; any other spec_version is rejected. Loads the new run fields and the
--    firm's service type for a firm it adds (an existing firm is never changed here: enrich, don't overwrite).
-- 5. audit_summary: grade from the 100-point total (A 65+, B 50-64, C 30-49, D below 30); D whatever the points for
--    No readable website or identity not confirmed; no F; unverified audits have no grade and no rank; historical
--    (pre-2.14) audits are test data, never graded or ranked; commercial-only firms are not ranked.
-- 6. Official audit (Spec v2.14 §13 "Official audit (v2.14: agent audits retired)", Tim 2026-11-28): the official
--    audit is the harness audit run by Claude. Where several harness audits exist for the same firm, query and
--    evidence date, the latest complete one is official (complete = website access resolved and reconciliation
--    passes); audits are not combined by majority and consolidated_from lists only that audit. A 2.14 audit from
--    any other agent is rejected by the loader and by a table check. The official audit is derived, never stored:
--    audit_summary.official / current_official and the official_audits view. Cards and rankings use each firm's
--    latest complete official audit for the query (current_official). Historical (pre-2.14) audits, including the
--    v2.6-v2.13 majority-consolidated official rows, keep their stored audit_role / consolidated_from unchanged and
--    are test data, not re-graded.

-- 1. Service type on the central firm list ------------------------------------------------------------------------
alter table public.firms add column if not exists service_type text not null default 'not_set';
alter table public.firms drop constraint if exists firms_service_type_check;
-- The test project already has service_type from the 2026-11-24 migration spec_v2_14_service_type_identity, spelled
-- 'not set'; the v2.14 documents use not_set.
update public.firms set service_type = 'not_set' where service_type = 'not set';
alter table public.firms alter column service_type set default 'not_set';
alter table public.firms add constraint firms_service_type_check
  check (service_type in ('residential', 'commercial', 'both', 'not_set'));
comment on column public.firms.service_type is
  'Spec v2.14 §13: residential, commercial, both or not_set. Set from the firm''s own website or listing; sources that '
  'disagree go to the review queue and the value stays not_set until a person decides. Commercial-only firms are left '
  'out of residential queries, audits and rankings.';

-- 2. Audit run-block fields ---------------------------------------------------------------------------------------
alter table public.audits
  add column if not exists no_readable_website     boolean not null default false,
  add column if not exists access_reason           text,
  add column if not exists identity_not_confirmed  boolean not null default false;
alter table public.audits drop constraint if exists audits_access_reason_check;
alter table public.audits add constraint audits_access_reason_check check (
  (no_readable_website and access_reason in ('NO-WEBSITE', 'CERT-INVALID', 'PARKED', 'DEAD', 'SUSPENDED',
                                             'WRONG-CONTENT', 'BLOCKED', 'JS-ONLY'))
  or (not no_readable_website and access_reason is null));
comment on column public.audits.no_readable_website is
  'Spec v2.14 §5: the firm has no website, or its website is unreadable for a reason on the firm''s side; scored from '
  'its listings, grade capped at D, flagged No readable website. False on historical (pre-2.14) audits.';
comment on column public.audits.access_reason is
  'Spec v2.14 §4.1.1: the Inability to Access Website Reason when no_readable_website is true, otherwise null.';
comment on column public.audits.identity_not_confirmed is
  'Spec v2.14 §6.6: the website names a different business from the listings with no phone, address or licence tie; '
  'grade capped at D.';
comment on column public.audits.f_reason is
  'Historical only (spec 2.1-2.6, where a firm-side website failure was Grade F). Grade F is retired in v2.14.';

-- 2b. A 2.14 audit is a raw harness audit (Spec v2.14 §13: agent audits retired; the official audit is derived, not
--     stored). Historical rows are not touched by this check.
alter table public.audits drop constraint if exists audits_v214_harness_only_check;
alter table public.audits add constraint audits_v214_harness_only_check check (
  spec_version <> '2.14'
  or (lower(btrim(vendor)) = 'ai sharc' and lower(btrim(product)) = 'harness'
      and audit_role = 'raw' and consolidated_from = '[]'::jsonb));
comment on column public.audits.audit_role is
  'Historical (v2.6-v2.13): ''official'' marked an audit consolidated by per-Item majority with agent audits. Spec v2.14 '
  '§13 retires that: every 2.14 audit is stored ''raw''; the official 2.14 audit is derived in audit_summary / '
  'official_audits (latest complete harness audit per firm, query and evidence date).';
comment on column public.audits.consolidated_from is
  'Historical (v2.6-v2.13) consolidation sources. Always [] on a stored 2.14 audit; official_audits.consolidated_from '
  'lists only the official harness audit (Spec v2.14 §13).';

-- 3. 48 audit rows ------------------------------------------------------------------------------------------------
alter table public.audit_rows drop constraint if exists audit_rows_seq_no_check;
alter table public.audit_rows add constraint audit_rows_seq_no_check check (seq_no between 1 and 48);

-- 4. Loader -------------------------------------------------------------------------------------------------------
-- Input: the bundle written by loader/build_bundle.py: {"audits": [{file, file_hash, firm{}, audit{}, rows[],
-- delivery_check{}}]}. Same rules as before (Spec §13 file naming; a file whose sha256 is already loaded is skipped;
-- a re-check is a new audit; checked_at must match the filename timestamp; one bad audit is rejected and the rest
-- still load), plus the row counts by spec_version and the v2.14 run fields.
create or replace function public.load_audit_bundle(bundle jsonb)
returns jsonb
language plpgsql
set search_path = public, pg_temp
as $fn$
declare
  x         jsonb;
  a         jsonb;
  new_id    bigint;
  fname     text;
  ts        text;
  ver       text;
  n_rows    int;
  n_cat     int;
  n_item    int;
  n_sugg    int;
  want      int[];
  nrw       boolean;
  reason    text;
  loaded    jsonb := '[]'::jsonb;
  skipped   jsonb := '[]'::jsonb;
  rejected  jsonb := '[]'::jsonb;
begin
  for x in select * from jsonb_array_elements(bundle -> 'audits') loop
    fname := x ->> 'file';
    a     := x -> 'audit';
    if exists (select 1 from audits where file_hash = x ->> 'file_hash') then
      skipped := skipped || jsonb_build_object('file', fname, 'reason', 'already loaded (same file hash)');
      continue;
    end if;
    begin
      ts := a ->> 'checked_at';
      if ts !~ '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$' then
        raise exception 'checked_at % is not ISO 8601 with seconds and offset', ts;
      end if;
      if split_part(fname, '__', 4) <> replace(substr(ts,1,10),'-','') || 'T' || replace(substr(ts,12,8),':','') || replace(substr(ts,20),':','') then
        raise exception 'checked_at % does not match filename timestamp %', ts, split_part(fname, '__', 4);
      end if;

      -- Row counts by spec_version (Spec v2.14 §13).
      ver := a ->> 'spec_version';
      if ver = '2.14' then
        want := array[48, 7, 27, 14];
      elsif ver in ('2.1', '2.2', '2.3', '2.4', '2.5', '2.6') then
        want := array[36, 7, 21, 8];   -- historical test data, accepted as before
      else
        raise exception 'spec_version % not accepted (2.14, or historical 2.1-2.6)', ver;
      end if;
      n_rows := jsonb_array_length(x -> 'rows');
      select count(*) filter (where r ->> 'row_type' = 'Category result'),
             count(*) filter (where r ->> 'row_type' = 'Item'),
             count(*) filter (where r ->> 'row_type' = 'Ranking Suggestion')
        into n_cat, n_item, n_sugg
        from jsonb_array_elements(x -> 'rows') r;
      -- Spec v2.14 §13 (Tim 2026-11-28): agent audits are retired; a 2.14 audit is the harness audit. Historical
      -- audits keep whatever vendor/product they carry.
      if ver = '2.14' and (lower(btrim(coalesce(a ->> 'vendor', ''))) <> 'ai sharc'
                           or lower(btrim(coalesce(a ->> 'product', ''))) <> 'harness') then
        raise exception 'vendor/product %/% not accepted for spec_version 2.14: agent audits are retired (Spec v2.14 §13); a 2.14 audit is the harness audit (AI Sharc / harness)',
          a ->> 'vendor', a ->> 'product';
      end if;
      if n_rows <> want[1] or n_cat <> want[2] or n_item <> want[3] or n_sugg <> want[4] then
        raise exception 'row counts % (%/%/%) do not reconcile to % (%/%/%) for spec_version %',
          n_rows, n_cat, n_item, n_sugg, want[1], want[2], want[3], want[4], ver;
      end if;

      -- v2.14 run-block fields; false / null on historical files.
      if ver = '2.14' then
        if jsonb_typeof(a -> 'no_readable_website') <> 'boolean' or jsonb_typeof(a -> 'identity_not_confirmed') <> 'boolean' then
          raise exception 'no_readable_website and identity_not_confirmed must be booleans on a 2.14 audit';
        end if;
        nrw := (a ->> 'no_readable_website')::boolean;
        reason := nullif(a ->> 'access_reason', '');
      else
        nrw := false;
        reason := null;
      end if;

      -- The harness audits firms from the central firm list, so the firm normally exists already. A firm it does
      -- not know is added with its verification status, where it came from and its service type. An existing firm
      -- is never changed here (enrich, don't overwrite).
      insert into firms (firm_id, name, primary_business_category, website_url, trade, meta_place_id,
                         verification_status, discovery_source, service_type)
      select x #>> '{firm,firm_id}', x #>> '{firm,name}', x #>> '{firm,primary_business_category}',
             x #>> '{firm,website_url}', x #>> '{firm,trade}', x #>> '{firm,meta_place_id}',
             case when coalesce(x #>> '{firm,website_url}', x #>> '{firm,meta_place_id}') is not null
                  then 'verified' else 'unverified' end,
             'harness audit ' || coalesce(a ->> 'run_id', ''),
             coalesce(nullif(x #>> '{firm,service_type}', ''), 'not_set')
      on conflict (firm_id) do nothing;

      insert into audits (firm_id, run_id, query, town_zip, query_id, checked_at, checked_at_text, spec_version, vendor, product,
                          evidence_source, file_hash, primary_email, primary_email_source, website_home, service_page, harness,
                          website_unreadable, unverified, unverified_reason, f_reason,
                          no_readable_website, access_reason, identity_not_confirmed)
      values (x #>> '{firm,firm_id}', a ->> 'run_id', a ->> 'query', a ->> 'town_zip', a ->> 'query_id', ts::timestamptz, ts,
              ver, a ->> 'vendor', a ->> 'product', a ->> 'evidence_source', x ->> 'file_hash',
              nullif(nullif(a ->> 'primary_email', 'None'), ''), nullif(a ->> 'primary_email_source', ''),
              a ->> 'website_home', a ->> 'service_page', a ->> 'harness',
              coalesce((a ->> 'website_unreadable')::boolean, false), coalesce((a ->> 'unverified')::boolean, false),
              nullif(a ->> 'unverified_reason', ''), nullif(a ->> 'f_reason', ''),
              nrw, reason, case when ver = '2.14' then (a ->> 'identity_not_confirmed')::boolean else false end)
      returning audit_id into new_id;

      insert into audit_rows (audit_id, seq_no, stage, row_type, category_or_gate, item, result, source_url, evidence_note,
                              why_it_matters, website_change, listing_change, operational_change, fix_priority, counts_toward, populates)
      select new_id, (r ->> 'seq_no')::int, r ->> 'stage', r ->> 'row_type', r ->> 'category_or_gate', r ->> 'item', r ->> 'result',
             r ->> 'source_url', r ->> 'evidence_note', r ->> 'why_it_matters', r ->> 'website_change', r ->> 'listing_change',
             r ->> 'operational_change', r ->> 'fix_priority', r ->> 'counts_toward', r ->> 'populates'
      from jsonb_array_elements(x -> 'rows') r;

      if jsonb_typeof(x -> 'delivery_check') = 'object' then
        insert into delivery_checks (audit_id, date_checked, published_business_email, emails_found, primary_email, primary_email_source,
                                     primary_email_rule, collection_method, do_not_harvest_notice_present, notice_wording,
                                     notice_wording_page, notice_type, can_spam_requirements_met, can_spam_note, delivery_route,
                                     delivery_route_reason, note)
        select new_id, (d ->> 'date_checked')::date, d ->> 'published_business_email',
               case jsonb_typeof(d -> 'emails_found') when 'array' then d -> 'emails_found'
                                                       when 'string' then (d ->> 'emails_found')::jsonb
                                                       else '[]'::jsonb end,
               d ->> 'primary_email', nullif(d ->> 'primary_email_source', ''), d ->> 'primary_email_rule', d ->> 'collection_method',
               d ->> 'do_not_harvest_notice_present', d ->> 'notice_wording', d ->> 'notice_wording_page', d ->> 'notice_type',
               d ->> 'can_spam_requirements_met', d ->> 'can_spam_note', d ->> 'delivery_route', d ->> 'delivery_route_reason', d ->> 'note'
        from (select x -> 'delivery_check' as d) q;
      end if;

      loaded := loaded || jsonb_build_object('file', fname, 'audit_id', new_id);
    exception when others then
      rejected := rejected || jsonb_build_object('file', fname, 'reason', sqlerrm);
    end;
  end loop;
  return jsonb_build_object('loaded', jsonb_array_length(loaded), 'skipped', skipped, 'rejected', rejected, 'audits', loaded);
end;
$fn$;

revoke all on function public.load_audit_bundle(jsonb) from public, anon, authenticated;
grant execute on function public.load_audit_bundle(jsonb) to service_role;

-- 5. Derived figures (Spec v2.14 §8). Never stored. --------------------------------------------------------------
-- The column set changes (no F; new flags), so the view is dropped and re-created; nothing else depends on it.
drop view if exists public.audit_summary;
create view public.audit_summary with (security_invoker = true) as
with r as (
  select
    audit_id,
    count(*)                                                        as rows_total,
    count(*) filter (where row_type = 'Category result')            as category_rows,
    count(*) filter (where row_type = 'Item')                       as item_rows,
    count(*) filter (where row_type = 'Ranking Suggestion')         as ranking_rows,
    count(*) filter (where row_type = 'Item' and result in ('Pass','Pass with warning')) as passed_items_raw,
    count(*) filter (where row_type = 'Item' and result not in ('Pass','Pass with warning')) as failed_items_raw,
    coalesce(sum((regexp_match(result, '^(\d+) of'))[1]::int) filter (where row_type = 'Category result'), 0) as points_raw,
    coalesce(sum((regexp_match(result, 'of (\d+) points'))[1]::int) filter (where row_type = 'Category result'), 0) as points_available
  from public.audit_rows
  group by audit_id
), s as (
  select
    a.audit_id, a.firm_id, f.name as firm, f.service_type, a.query_id, a.query, a.town_zip, a.checked_at, a.checked_at_text,
    a.vendor, a.product, a.audit_role, a.spec_version,
    r.rows_total, r.category_rows, r.item_rows, r.ranking_rows, r.points_available,
    (a.spec_version <> '2.14') as historical,
    case when a.spec_version = '2.14'
         then (r.rows_total = 48 and r.category_rows = 7 and r.item_rows = 27 and r.ranking_rows = 14)
         else (r.rows_total = 36 and r.category_rows = 7 and r.item_rows = 21 and r.ranking_rows = 8)
    end as reconciles,
    case
      when a.spec_version <> '2.14' then 'historical'
      when a.unverified then 'unverified'
      when a.no_readable_website then 'no readable website'
      else 'readable'
    end as access_status,
    a.no_readable_website, a.access_reason, a.identity_not_confirmed, a.unverified_reason, a.f_reason,
    substr(a.checked_at_text, 1, 10)::date as evidence_date,
    r.points_raw, r.passed_items_raw, r.failed_items_raw
  from public.audits a
  join public.firms f using (firm_id)
  join r using (audit_id)
), g as (
  select s.*,
    (access_status in ('readable', 'no readable website')) as graded,
    case when points_raw >= 65 then 'A' when points_raw >= 50 then 'B' when points_raw >= 30 then 'C' else 'D' end as band
  from s
), c as (
  -- Complete (Spec v2.14 §13, §8): website access resolved and reconciliation passes. Only 2.14 audits qualify.
  select g.*, (not historical and graded and reconciles) as complete from g
), o as (
  -- Official audit (Spec v2.14 §13): the latest complete harness audit per firm, query and evidence date. No
  -- majority: one audit, never a combination. current_official = the latest of those for the firm and query, which
  -- is what cards and rankings use.
  select c.*,
    (complete and row_number() over (partition by firm_id, query_id, evidence_date, complete
                                     order by checked_at desc, audit_id desc) = 1) as official,
    (complete and row_number() over (partition by firm_id, query_id, complete
                                     order by checked_at desc, audit_id desc) = 1) as current_official
  from c
), k as (
  select o.*, (current_official and coalesce(service_type, 'not_set') <> 'commercial') as ranked from o
)
select
  audit_id, firm_id, firm, service_type, query_id, query, town_zip, checked_at, checked_at_text, vendor, product, audit_role,
  spec_version, historical, access_status, no_readable_website, access_reason, identity_not_confirmed,
  unverified_reason, f_reason, evidence_date, complete, official, current_official,
  array_remove(array[case when no_readable_website then 'No readable website' end,
                     case when identity_not_confirmed then 'Identity not confirmed' end], null) as flags,
  case when graded then points_raw end        as total_points,
  case when graded then passed_items_raw end  as passed_items,
  case when graded then failed_items_raw end  as high_issues,
  case when graded then band end              as points_grade,
  case
    when not graded then null
    when no_readable_website or identity_not_confirmed then 'D'
    else band
  end as grade,
  -- Eligible rank within the same query and town/ZIP, over each firm's current official audit only (one per firm):
  -- total points, then fewest High issues. Flagged and capped firms are ranked on their points (the flag is shown
  -- beside the name). Spec §8 tie-break 3 (original ranking in the reviewed set) is not stored yet, so ties share a rank.
  case when ranked then
    rank() over (partition by query_id, town_zip, ranked order by points_raw desc, failed_items_raw asc)
  end as eligible_rank,
  case when ranked then
    count(*) over (partition by query_id, town_zip, ranked)
  end as eligible_count,
  points_available, rows_total, category_rows, item_rows, ranking_rows, reconciles
from k;

-- 6. Official audits (Spec v2.14 §13, Tim 2026-11-28). Derived, never stored. -------------------------------------
-- One row per firm, query and evidence date: the latest complete harness audit. consolidated_from lists only that
-- audit; superseded_audits lists the other 2.14 harness audits of the same firm, query and evidence date (re-runs,
-- incomplete audits), which are kept as raw audits and never combined.
drop view if exists public.official_audits;
create view public.official_audits with (security_invoker = true) as
select
  s.audit_id, s.firm_id, s.firm, s.service_type, s.query_id, s.query, s.town_zip, s.evidence_date, s.checked_at,
  s.checked_at_text, s.vendor, s.product, s.spec_version, s.current_official,
  jsonb_build_array(s.audit_id) as consolidated_from,
  coalesce((select jsonb_agg(x.audit_id order by x.checked_at, x.audit_id)
              from public.audit_summary x
             where not x.historical and x.firm_id = s.firm_id and x.query_id = s.query_id
               and x.evidence_date = s.evidence_date and x.audit_id <> s.audit_id), '[]'::jsonb) as superseded_audits,
  s.access_status, s.flags, s.total_points, s.passed_items, s.high_issues, s.grade, s.eligible_rank, s.eligible_count
from public.audit_summary s
where s.official;
comment on view public.official_audits is
  'Spec v2.14 §13: the official audit is the harness audit run by Claude; for the same firm, query and evidence date '
  'the latest complete one (no majority consolidation with agent audits). current_official marks the one cards and '
  'rankings use. Historical (pre-2.14) audits are not listed.';
