-- Spec v2.25 (approved by Tim 2026-12-15: new rubric, read gaps, strong listing; released by PR #67). Test database only.
-- Same structure as 20261212200000_spec_v2_21_facebook_pages.sql.
--
-- 1. audit_rows.seq_no 1-57 (a v2.25 audit has 57 rows: 7 Category results + 32 Items + 18 Ranking Suggestions;
--    C2.5-C2.8, C5.3 and C7.5 added). New audit_rows.gap_side / gap_reason (Spec v2.25 §4.3 rule 2b, §13).
--    New audits.strong_listing / strong_listing_platform (§5: the yes/no and the platform only, never the figures).
-- 2. audits: the harness-only check covers 2.25.
-- 3. load_audit_bundle(): 2.25 must reconcile to 57 rows (7/32/18) and loads the gap and strong-listing fields;
--    2.21, 2.19, 2.15, 2.14 and historical 2.1-2.6 still load.
-- 4. audit_summary: 2.25 bands (60/45/30), area cap retired for 2.25, strong-listing C. Older audits unchanged.
-- 5. Backfill gap_side / gap_reason on existing "Not read" Item rows (same text rules as the harness).

-- 1. Columns and seq_no range ---------------------------------------------------------------------------------------
alter table public.audit_rows drop constraint if exists audit_rows_seq_no_check;
alter table public.audit_rows add constraint audit_rows_seq_no_check check (seq_no between 1 and 57);

alter table public.audit_rows add column if not exists gap_side text;
alter table public.audit_rows add column if not exists gap_reason text;
alter table public.audit_rows drop constraint if exists audit_rows_gap_side_check;
alter table public.audit_rows add constraint audit_rows_gap_side_check check (gap_side is null or gap_side in ('firm', 'aisharc'));
comment on column public.audit_rows.gap_side is
  'Spec v2.25 §4.3 rule 2b: for an Item not read, whose side the gap is on: firm (the firm has nothing to read) or '
  'aisharc (AI Sharc did not read it yet; the card shows "Not checked yet"). Null for Items that were read.';
comment on column public.audit_rows.gap_reason is
  'Spec v2.25 §4.3 rule 2b: the read-gap reason code (for example NO-WEBSITE, META-NOT-LOOKED-UP, NO-SINGLE-MATCH).';

alter table public.audits add column if not exists strong_listing boolean not null default false;
alter table public.audits add column if not exists strong_listing_platform text;
alter table public.audits drop constraint if exists audits_strong_listing_platform_check;
alter table public.audits add constraint audits_strong_listing_platform_check
  check (strong_listing_platform is null or strong_listing_platform in ('google', 'yelp'));
comment on column public.audits.strong_listing is
  'Spec v2.25 §5: a confirmed Google or Yelp listing with a rating of at least 4.5 on at least 100 reviews. Only the '
  'yes/no and the platform are stored.';

-- 2. Harness-only check -------------------------------------------------------------------------------------------
alter table public.audits drop constraint if exists audits_v214_harness_only_check;
alter table public.audits add constraint audits_v214_harness_only_check check (
  spec_version not in ('2.14', '2.15', '2.19', '2.21', '2.25')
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

      -- Row counts by spec_version (Spec v2.25 §13).
      ver := a ->> 'spec_version';
      if ver = '2.25' then
        want := array[57, 7, 32, 18];
      elsif ver = '2.21' then
        want := array[51, 7, 26, 18];
      elsif ver = '2.19' then
        want := array[50, 7, 26, 17];
      elsif ver = '2.15' then
        want := array[51, 7, 27, 17];
      elsif ver = '2.14' then
        want := array[48, 7, 27, 14];
      elsif ver in ('2.1', '2.2', '2.3', '2.4', '2.5', '2.6') then
        want := array[36, 7, 21, 8];   -- historical test data, accepted as before
      else
        raise exception 'spec_version % not accepted (2.25, 2.21, 2.19, 2.15 or 2.14, or historical 2.1-2.6)', ver;
      end if;
      n_rows := jsonb_array_length(x -> 'rows');
      select count(*) filter (where r ->> 'row_type' = 'Category result'),
             count(*) filter (where r ->> 'row_type' = 'Item'),
             count(*) filter (where r ->> 'row_type' = 'Ranking Suggestion')
        into n_cat, n_item, n_sugg
        from jsonb_array_elements(x -> 'rows') r;
      -- Spec v2.14 §13 (Tim 2026-11-28): agent audits are retired; a 2.14 audit is the harness audit. Historical
      -- audits keep whatever vendor/product they carry.
      if ver in ('2.14', '2.15', '2.19', '2.21', '2.25') and (lower(btrim(coalesce(a ->> 'vendor', ''))) <> 'ai sharc'
                           or lower(btrim(coalesce(a ->> 'product', ''))) <> 'harness') then
        raise exception 'vendor/product %/% not accepted for spec_version %: agent audits are retired (Spec v2.14 §13); a % audit is the harness audit (AI Sharc / harness)',
          a ->> 'vendor', a ->> 'product', ver, ver;
      end if;
      if n_rows <> want[1] or n_cat <> want[2] or n_item <> want[3] or n_sugg <> want[4] then
        raise exception 'row counts % (%/%/%) do not reconcile to % (%/%/%) for spec_version %',
          n_rows, n_cat, n_item, n_sugg, want[1], want[2], want[3], want[4], ver;
      end if;

      -- v2.14 / v2.15 run-block fields; false / null on historical files.
      if ver in ('2.14', '2.15', '2.19', '2.21', '2.25') then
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
                          no_readable_website, access_reason, identity_not_confirmed,
                          strong_listing, strong_listing_platform)
      values (x #>> '{firm,firm_id}', a ->> 'run_id', a ->> 'query', a ->> 'town_zip', a ->> 'query_id', ts::timestamptz, ts,
              ver, a ->> 'vendor', a ->> 'product', a ->> 'evidence_source', x ->> 'file_hash',
              nullif(nullif(a ->> 'primary_email', 'None'), ''), nullif(a ->> 'primary_email_source', ''),
              a ->> 'website_home', a ->> 'service_page', a ->> 'harness',
              coalesce((a ->> 'website_unreadable')::boolean, false), coalesce((a ->> 'unverified')::boolean, false),
              nullif(a ->> 'unverified_reason', ''), nullif(a ->> 'f_reason', ''),
              nrw, reason, case when ver in ('2.14', '2.15', '2.19', '2.21', '2.25') then (a ->> 'identity_not_confirmed')::boolean else false end,
              -- Spec v2.25 §5: the strong-listing yes/no and platform only (never the rating or review figures).
              case when ver = '2.25' then coalesce((a ->> 'strong_listing')::boolean, false) else false end,
              case when ver = '2.25' and coalesce((a ->> 'strong_listing')::boolean, false)
                   then nullif(a ->> 'strong_listing_platform', '') end)
      returning audit_id into new_id;

      insert into audit_rows (audit_id, seq_no, stage, row_type, category_or_gate, item, result, source_url, evidence_note,
                              why_it_matters, website_change, listing_change, operational_change, fix_priority, counts_toward, populates,
                              gap_side, gap_reason)
      select new_id, (r ->> 'seq_no')::int, r ->> 'stage', r ->> 'row_type', r ->> 'category_or_gate', r ->> 'item', r ->> 'result',
             r ->> 'source_url', r ->> 'evidence_note', r ->> 'why_it_matters', r ->> 'website_change', r ->> 'listing_change',
             r ->> 'operational_change', r ->> 'fix_priority', r ->> 'counts_toward', r ->> 'populates',
             nullif(r ->> 'gap_side', ''), nullif(r ->> 'gap_reason', '')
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

-- 4. Derived figures (Spec v2.25 §8). Never stored. --------------------------------------------------------------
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
    (a.spec_version not in ('2.14', '2.15', '2.19', '2.21', '2.25')) as historical,
    case when a.spec_version = '2.25'
         then (r.rows_total = 57 and r.category_rows = 7 and r.item_rows = 32 and r.ranking_rows = 18)
         when a.spec_version = '2.21'
         then (r.rows_total = 51 and r.category_rows = 7 and r.item_rows = 26 and r.ranking_rows = 18)
         when a.spec_version = '2.19'
         then (r.rows_total = 50 and r.category_rows = 7 and r.item_rows = 26 and r.ranking_rows = 17)
         when a.spec_version = '2.15'
         then (r.rows_total = 51 and r.category_rows = 7 and r.item_rows = 27 and r.ranking_rows = 17)
         when a.spec_version = '2.14'
         then (r.rows_total = 48 and r.category_rows = 7 and r.item_rows = 27 and r.ranking_rows = 14)
         else (r.rows_total = 36 and r.category_rows = 7 and r.item_rows = 21 and r.ranking_rows = 8)
    end as reconciles,
    case
      when a.spec_version not in ('2.14', '2.15', '2.19', '2.21', '2.25') then 'historical'
      when a.unverified then 'unverified'
      when a.no_readable_website then 'no readable website'
      else 'readable'
    end as access_status,
    a.no_readable_website, a.access_reason, a.identity_not_confirmed, a.strong_listing, a.strong_listing_platform,
    -- Area cap (Spec v2.15 §8): 2.15, 2.19 and 2.21 audits only; retired for 2.25 audits (Spec v2.25 §8).
    (a.spec_version in ('2.15', '2.19', '2.21') and not a.unverified and not a.no_readable_website and not coalesce(r.c21_passed, false))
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
    case when spec_version = '2.25'
         -- Spec v2.25 §8: A 60+, B 45-59, C 30-44, D below 30.
         then case when points_raw >= 60 then 'A' when points_raw >= 45 then 'B' when points_raw >= 30 then 'C' else 'D' end
         else case when points_raw >= 65 then 'A' when points_raw >= 50 then 'B' when points_raw >= 30 then 'C' else 'D' end
    end as band
  from s
), c as (
  -- Complete (Spec §13, §8): website access resolved and reconciliation passes. Only 2.14, 2.15, 2.19, 2.21 and 2.25 audits qualify.
  select g.*, (not historical and graded and reconciles) as complete from g
), o as (
  -- Official audit (Spec §13): the latest complete harness audit per firm, query and evidence date. No majority: one
  -- audit, never a combination. current_official = the latest of those for the firm and query, which is what cards
  -- and rankings use (a 2.21 re-audit supersedes the firm's 2.19, 2.15 or 2.14 audit for that query).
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
  strong_listing, strong_listing_platform, unverified_reason, f_reason, evidence_date, complete, official, current_official,
  array_remove(array[case when no_readable_website then 'No readable website' end,
                     case when identity_not_confirmed then 'Identity not confirmed' end,
                     case when area_not_confirmed then 'Area not confirmed' end,
                     case when no_readable_website and spec_version = '2.25' and strong_listing
                          then 'Strong listing' end], null) as flags,
  case when graded then points_raw end        as total_points,
  case when graded then passed_items_raw end  as passed_items,
  case when graded then failed_items_raw end  as high_issues,
  case when graded then band end              as points_grade,
  case
    when not graded then null
    when identity_not_confirmed then 'D'
    -- Spec v2.25 §5: no readable website but a strong listing (Google or Yelp, 4.5+ on 100+ reviews) is graded C.
    when no_readable_website and spec_version = '2.25' and strong_listing then 'C'
    when no_readable_website then 'D'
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
  'Spec v2.25 §8, §13: derived grade, flags and eligible rank per audit. 2.25 audits: 57 rows (7/32/18), points v5, '
  'A 60+, B 45-59, C 30-44, D below 30, no area cap; D for identity not confirmed; D for No readable website unless '
  'a strong listing (Google or Yelp 4.5+ on 100+ reviews), then C. 2.14-2.21 audits keep A 65+, B 50-64, C 30-49, '
  'D below 30, with the area cap on 2.15, 2.19 and 2.21. Never stored.';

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
  'Spec v2.14-v2.25 §13: the official audit is the harness audit run by Claude; for the same firm, query and evidence '
  'date the latest complete one (no majority consolidation with agent audits). current_official marks the one cards '
  'and rankings use. Historical (pre-2.14) audits are not listed.';


-- 5. Backfill read gaps on existing audits (Spec v2.25 rule 2b; the same text rules as engine.classify_read_gap). ---
-- Only Item rows recorded as not read; Items that were read keep null (a plain Missing is a finding about the firm).
update public.audit_rows r
set gap_side = g.side, gap_reason = g.reason
from (
  select r2.audit_id, r2.seq_no,
    case
      when lower(r2.evidence_note) like '%no readable website%' and a.access_reason is not null then 'firm'
      when it = 'G6.1' and lower(r2.evidence_note) like '%no results for any search%' then 'firm'
      when it = 'G6.1' and lower(r2.evidence_note) like '%name and street address match%' then 'firm'
      when it in ('C1.1', 'C1.2', 'C1.4') and lower(r2.evidence_note) like '%no listing exists on any platform%' then 'firm'
      when it = 'C7.4' and lower(r2.evidence_note) like '%http 404%' then 'firm'
      else 'aisharc'
    end as side,
    case
      when lower(r2.evidence_note) like '%no readable website%' and a.access_reason is not null then a.access_reason
      when lower(r2.evidence_note) like '%audit unverified%' then 'AUDIT-UNVERIFIED'
      when it = 'G6.2' and (lower(r2.evidence_note) like '%no meta place id%' or lower(r2.evidence_note) like '%has not been checked%')
        then 'META-NOT-LOOKED-UP'
      when it = 'G6.2' then 'META-NOT-READ'
      when it = 'G6.1' and lower(r2.evidence_note) like '%no results for any search%' then 'NO-GOOGLE-LISTING'
      when it = 'G6.1' and lower(r2.evidence_note) like '%name and street address match%' then 'GOOGLE-PHONE-DIFFERS'
      when it = 'G6.1' then 'NO-SINGLE-MATCH'
      when it = 'G6.3' and (r2.evidence_note like '%403%' or lower(r2.evidence_note) like '%blocked%') then 'YELP-BLOCKED'
      when it = 'G6.3' then 'YELP-NOT-READ'
      when it in ('C1.1', 'C1.2', 'C1.4') and lower(r2.evidence_note) like '%no listing exists on any platform%' then 'NO-LISTING'
      when it in ('C1.1', 'C1.2', 'C1.4') then 'NO-LISTING-CONFIRMED'
      when it = 'C7.4' and lower(r2.evidence_note) like '%http 404%' then 'NO-SITEMAP'
      when it in ('C7.1', 'C7.2', 'C7.4') then 'PAGE-NOT-READ'
      else 'NOT-READ'
    end as reason
  from (select x.*, split_part(x.item, ' ', 1) as it from public.audit_rows x) r2
  join public.audits a using (audit_id)
  where r2.row_type = 'Item' and r2.gap_side is null
    and (r2.result = 'Not accessible'
         or (r2.result = 'Missing' and r2.evidence_note like 'Not read (recorded as Missing, Spec v2.17): %'))
) g
where r.audit_id = g.audit_id and r.seq_no = g.seq_no;
