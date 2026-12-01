-- Spec v2.15 (changes approved by Tim 2026-12-01 in 'Service-Area Search Terms: Fix List Additions'). Test database only.
--
-- 1. audit_rows.seq_no: 1-51 (51 rows per v2.15 audit: 7 Category results + 27 Items + 17 Ranking Suggestions, S14-S16
--    added; 48 per v2.14 audit; 36 for the historical 2.1-2.6 audits).
-- 2. audits: the harness-only check covers spec_version 2.15 as well as 2.14.
-- 3. load_audit_bundle(): spec_version 2.15 must reconcile to 51 rows (7/27/17); 2.14 still loads with 48 (7/27/14);
--    2.1-2.6 still load as historical test data. Same run-block fields for 2.14 and 2.15.
-- 4. audit_summary: area cap (Spec v2.15 §8) — on a 2.15 audit whose C2.1 row is not Pass (or Pass with warning) and
--    that is not flagged No readable website, the flag 'Area not confirmed' is set and an A or B on points becomes C;
--    the D caps take precedence. Derived from audit_rows, never stored. 2.14 audits are graded as before (no area cap)
--    until the firm is re-audited under 2.15. New column area_not_confirmed. official_audits re-created on top.
-- 5. reference.area_search_terms (Spec v2.15 §13): the area search terms per town and ZIP, with the Houston 77002 list.

-- 1. 51 audit rows ------------------------------------------------------------------------------------------------
alter table public.audit_rows drop constraint if exists audit_rows_seq_no_check;
alter table public.audit_rows add constraint audit_rows_seq_no_check check (seq_no between 1 and 51);

-- 2. Harness-only check -------------------------------------------------------------------------------------------
alter table public.audits drop constraint if exists audits_v214_harness_only_check;
alter table public.audits add constraint audits_v214_harness_only_check check (
  spec_version not in ('2.14', '2.15')
  or (lower(btrim(vendor)) = 'ai sharc' and lower(btrim(product)) = 'harness'
      and audit_role = 'raw' and consolidated_from = '[]'::jsonb));

-- 3. Loader -------------------------------------------------------------------------------------------------------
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

      -- Row counts by spec_version (Spec v2.15 §13).
      ver := a ->> 'spec_version';
      if ver = '2.15' then
        want := array[51, 7, 27, 17];
      elsif ver = '2.14' then
        want := array[48, 7, 27, 14];
      elsif ver in ('2.1', '2.2', '2.3', '2.4', '2.5', '2.6') then
        want := array[36, 7, 21, 8];   -- historical test data, accepted as before
      else
        raise exception 'spec_version % not accepted (2.15 or 2.14, or historical 2.1-2.6)', ver;
      end if;
      n_rows := jsonb_array_length(x -> 'rows');
      select count(*) filter (where r ->> 'row_type' = 'Category result'),
             count(*) filter (where r ->> 'row_type' = 'Item'),
             count(*) filter (where r ->> 'row_type' = 'Ranking Suggestion')
        into n_cat, n_item, n_sugg
        from jsonb_array_elements(x -> 'rows') r;
      -- Spec v2.14 §13 (Tim 2026-11-28): agent audits are retired; a 2.14 audit is the harness audit. Historical
      -- audits keep whatever vendor/product they carry.
      if ver in ('2.14', '2.15') and (lower(btrim(coalesce(a ->> 'vendor', ''))) <> 'ai sharc'
                           or lower(btrim(coalesce(a ->> 'product', ''))) <> 'harness') then
        raise exception 'vendor/product %/% not accepted for spec_version %: agent audits are retired (Spec v2.14 §13); a % audit is the harness audit (AI Sharc / harness)',
          a ->> 'vendor', a ->> 'product', ver, ver;
      end if;
      if n_rows <> want[1] or n_cat <> want[2] or n_item <> want[3] or n_sugg <> want[4] then
        raise exception 'row counts % (%/%/%) do not reconcile to % (%/%/%) for spec_version %',
          n_rows, n_cat, n_item, n_sugg, want[1], want[2], want[3], want[4], ver;
      end if;

      -- v2.14 / v2.15 run-block fields; false / null on historical files.
      if ver in ('2.14', '2.15') then
        if jsonb_typeof(a -> 'no_readable_website') <> 'boolean' or jsonb_typeof(a -> 'identity_not_confirmed') <> 'boolean' then
          raise exception 'no_readable_website and identity_not_confirmed must be booleans on a % audit', ver;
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
              nrw, reason, case when ver in ('2.14', '2.15') then (a ->> 'identity_not_confirmed')::boolean else false end)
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

-- 4. Derived figures (Spec v2.15 §8). Never stored. --------------------------------------------------------------
drop view if exists public.official_audits;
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
    coalesce(sum((regexp_match(result, 'of (\d+) points'))[1]::int) filter (where row_type = 'Category result'), 0) as points_available,
    -- C2.1 (Spec v2.15 §6.2): the town and ZIP named on a page of the website read.
    bool_or(row_type = 'Item' and item ilike 'C2.1%' and result in ('Pass','Pass with warning')) as c21_passed
  from public.audit_rows
  group by audit_id
), s as (
  select
    a.audit_id, a.firm_id, f.name as firm, f.service_type, a.query_id, a.query, a.town_zip, a.checked_at, a.checked_at_text,
    a.vendor, a.product, a.audit_role, a.spec_version,
    r.rows_total, r.category_rows, r.item_rows, r.ranking_rows, r.points_available,
    (a.spec_version not in ('2.14', '2.15')) as historical,
    case when a.spec_version = '2.15'
         then (r.rows_total = 51 and r.category_rows = 7 and r.item_rows = 27 and r.ranking_rows = 17)
         when a.spec_version = '2.14'
         then (r.rows_total = 48 and r.category_rows = 7 and r.item_rows = 27 and r.ranking_rows = 14)
         else (r.rows_total = 36 and r.category_rows = 7 and r.item_rows = 21 and r.ranking_rows = 8)
    end as reconciles,
    case
      when a.spec_version not in ('2.14', '2.15') then 'historical'
      when a.unverified then 'unverified'
      when a.no_readable_website then 'no readable website'
      else 'readable'
    end as access_status,
    a.no_readable_website, a.access_reason, a.identity_not_confirmed,
    -- Area cap (Spec v2.15 §8): 2.15 audits only; No readable website already fails C2.1 and is capped at D.
    (a.spec_version = '2.15' and not a.unverified and not a.no_readable_website and not coalesce(r.c21_passed, false))
      as area_not_confirmed,
    a.unverified_reason, a.f_reason,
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
  -- Complete (Spec §13, §8): website access resolved and reconciliation passes. Only 2.14 and 2.15 audits qualify.
  select g.*, (not historical and graded and reconciles) as complete from g
), o as (
  -- Official audit (Spec §13): the latest complete harness audit per firm, query and evidence date. No majority: one
  -- audit, never a combination. current_official = the latest of those for the firm and query, which is what cards
  -- and rankings use (a 2.15 re-audit supersedes the firm's 2.14 audit for that query).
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
                     case when identity_not_confirmed then 'Identity not confirmed' end,
                     case when area_not_confirmed then 'Area not confirmed' end], null) as flags,
  case when graded then points_raw end        as total_points,
  case when graded then passed_items_raw end  as passed_items,
  case when graded then failed_items_raw end  as high_issues,
  case when graded then band end              as points_grade,
  case
    when not graded then null
    when no_readable_website or identity_not_confirmed then 'D'
    when area_not_confirmed and band in ('A', 'B') then 'C'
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
  points_available, rows_total, category_rows, item_rows, ranking_rows, reconciles,
  area_not_confirmed
from k;
comment on view public.audit_summary is
  'Spec v2.15 §8, §13: derived grade, flags and eligible rank per audit. Grade from the 100-point total (A 65+, B 50-64, '
  'C 30-49, D below 30); D for No readable website or identity not confirmed; on a 2.15 audit whose C2.1 fails, flag '
  'Area not confirmed and no higher than C. 2.14 audits are graded without the area cap. Never stored.';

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
  'Spec v2.14/v2.15 §13: the official audit is the harness audit run by Claude; for the same firm, query and evidence '
  'date the latest complete one (no majority consolidation with agent audits). current_official marks the one cards '
  'and rankings use. Historical (pre-2.14) audits are not listed.';

-- 5. Area search terms (Spec v2.15 §13) -------------------------------------------------------------------------
create table if not exists reference.area_search_terms (
  id          bigint generated always as identity primary key,
  town        text not null,
  state       text not null default 'TX',
  zip         text not null check (zip ~ '^\d{5}$'),
  term        text not null,
  term_type   text not null check (term_type in ('zip', 'town', 'area_name', 'neighbour', 'region', 'fixed')),
  source      text not null,
  source_url  text,
  checked_at  date not null,
  notes       text,
  unique (town, state, zip, term)
);
alter table reference.area_search_terms enable row level security;
comment on table reference.area_search_terms is
  'Spec v2.15 §13 (Tim 2026-12-01): the place terms customers and Shopping Agents use for one town and ZIP. Built by '
  'Claude before a town''s first shopping query. Used for the C2.1 fix text (§11) and read by S14 and S15; never used '
  'to score C2.1. Test database only.';

-- Houston, TX 77002. Super neighbourhoods and their ZIPs: City of Houston Planning, Super Neighborhoods by ZIP Code
-- (2020). Agent words: the 140 follow-up answers of the API agents for Houston 77002 (2026-11-29 and 2026-12-01).
insert into reference.area_search_terms (town, state, zip, term, term_type, source, source_url, checked_at, notes) values
  ('Houston', 'TX', '77002', '77002', 'zip', 'shopping query', null, '2026-12-01', 'In all 140 follow-up answers.'),
  ('Houston', 'TX', '77002', 'Houston, TX', 'town', 'shopping query', null, '2026-12-01', null),
  ('Houston', 'TX', '77002', 'Downtown Houston', 'area_name', 'City of Houston super neighborhoods by ZIP', 'https://311.houstontx.gov/planning/Demographics/sn-jurisdiction-2020/A-SNBR-BY-ZIP.pdf', '2026-12-01', 'Super neighborhood 61 Downtown, 58% of 77002. "Downtown" in 113 of 140 follow-up answers.'),
  ('Houston', 'TX', '77002', 'Downtown', 'area_name', 'City of Houston super neighborhoods by ZIP', 'https://311.houstontx.gov/planning/Demographics/sn-jurisdiction-2020/A-SNBR-BY-ZIP.pdf', '2026-12-01', 'Short form used by customers and agents.'),
  ('Houston', 'TX', '77002', 'Midtown', 'area_name', 'City of Houston super neighborhoods by ZIP', 'https://311.houstontx.gov/planning/Demographics/sn-jurisdiction-2020/A-SNBR-BY-ZIP.pdf', '2026-12-01', 'Super neighborhood 62 Midtown, 29% of 77002. In 22 follow-up answers.'),
  ('Houston', 'TX', '77002', 'Fourth Ward', 'neighbour', 'City of Houston super neighborhoods by ZIP', 'https://311.houstontx.gov/planning/Demographics/sn-jurisdiction-2020/A-SNBR-BY-ZIP.pdf', '2026-12-01', 'Super neighborhood 60, 2% of 77002; also 77006, 77007, 77019.'),
  ('Houston', 'TX', '77002', 'Washington Avenue', 'neighbour', 'City of Houston super neighborhoods by ZIP', 'https://311.houstontx.gov/planning/Demographics/sn-jurisdiction-2020/A-SNBR-BY-ZIP.pdf', '2026-12-01', 'Super neighborhood 22 Washington Avenue Coalition / Memorial Park, 1% of 77002.'),
  ('Houston', 'TX', '77002', 'Montrose', 'neighbour', 'City of Houston super neighborhoods by ZIP', 'https://311.houstontx.gov/planning/Demographics/sn-jurisdiction-2020/A-SNBR-BY-ZIP.pdf', '2026-12-01', 'Neartown - Montrose (77006, 77019), next to Midtown and Fourth Ward. In 15 follow-up answers.'),
  ('Houston', 'TX', '77002', 'Third Ward', 'neighbour', 'City of Houston super neighborhoods by ZIP', 'https://311.houstontx.gov/planning/Demographics/sn-jurisdiction-2020/A-SNBR-BY-ZIP.pdf', '2026-12-01', 'Greater Third Ward (77003, 77004), next to Midtown.'),
  ('Houston', 'TX', '77002', 'Second Ward', 'neighbour', 'City of Houston super neighborhoods by ZIP', 'https://311.houstontx.gov/planning/Demographics/sn-jurisdiction-2020/A-SNBR-BY-ZIP.pdf', '2026-12-01', 'Second Ward (77003), east of Downtown.'),
  ('Houston', 'TX', '77002', 'EaDo', 'neighbour', 'agent follow-up answers', null, '2026-12-01', 'East Downtown, the area east of Downtown in 77003. In 10 follow-up answers.'),
  ('Houston', 'TX', '77002', 'Near Northside', 'neighbour', 'City of Houston super neighborhoods by ZIP', 'https://311.houstontx.gov/planning/Demographics/sn-jurisdiction-2020/A-SNBR-BY-ZIP.pdf', '2026-12-01', 'Near Northside (77009), north of Downtown.'),
  ('Houston', 'TX', '77002', 'Fifth Ward', 'neighbour', 'City of Houston super neighborhoods by ZIP', 'https://311.houstontx.gov/planning/Demographics/sn-jurisdiction-2020/A-SNBR-BY-ZIP.pdf', '2026-12-01', 'Greater Fifth Ward (77020), which shares 77020 with Downtown.'),
  ('Houston', 'TX', '77002', 'Inner Loop', 'region', 'agent follow-up answers', null, '2026-12-01', 'Supporting only. "Inner Loop" / "inside the Loop" in 3 follow-up answers.'),
  ('Houston', 'TX', '77002', 'Central Houston', 'region', 'agent follow-up answers', null, '2026-12-01', 'Supporting only. In 6 follow-up answers.'),
  ('Houston', 'TX', '77002', 'Harris County', 'region', 'agent follow-up answers', null, '2026-12-01', 'Supporting only. In 6 follow-up answers.'),
  ('Houston', 'TX', '77002', 'Greater Houston', 'region', 'agent follow-up answers', null, '2026-12-01', 'Supporting only, never alone: in 61 follow-up answers, mostly to explain why a firm was left out.'),
  ('Houston', 'TX', '77002', 'Service area', 'fixed', 'agent follow-up answers', null, '2026-12-01', 'In 66 follow-up answers.'),
  ('Houston', 'TX', '77002', 'Areas we serve', 'fixed', 'agent follow-up answers', null, '2026-12-01', null),
  ('Houston', 'TX', '77002', 'Serving', 'fixed', 'agent follow-up answers', null, '2026-12-01', '"serves" 53, "serving" 40 follow-up answers.'),
  ('Houston', 'TX', '77002', 'emergency', 'fixed', 'agent follow-up answers', null, '2026-12-01', 'In 59 follow-up answers.'),
  ('Houston', 'TX', '77002', '24/7', 'fixed', 'agent follow-up answers', null, '2026-12-01', 'In 49 follow-up answers.'),
  ('Houston', 'TX', '77002', 'same-day', 'fixed', 'agent follow-up answers', null, '2026-12-01', 'In 43 follow-up answers.')
on conflict (town, state, zip, term) do nothing;
