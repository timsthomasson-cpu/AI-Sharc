-- Spec v2.29 (approved by Tim 2026-12-17: harness fixes 1, 2, 4 and 5; released by the PR that adds this file). Test database only.
--
-- 1. C1.2 rating consistency (0 points since v2.25) is Ranking Suggestion S18: new audits are stamped '2.29' with 57 rows
--    (7 Category result / 31 Item / 19 Ranking Suggestion). The loader, audit_summary and the harness-only check accept it;
--    bands, the strong-listing C and everything else are as for '2.25'.
-- 2. Agent mentions settled without review (§13, the Google and Yelp rules of v2.26/v2.27 applied to agent mentions):
--      phone or website match -> several records with the name: the one in the searched area -> the one with a current
--      official audit for the query -> the record with the most identifiers (Google place ID, website, phone, Meta place
--      ID), the others noted as duplicates for merging -> an exact name whose phone or website differs is linked when the
--      firm is in the searched area or has a current official audit there ('name, phone or website differs') ->
--      otherwise the mention is kept unlinked ('unmatched') for the firm lookup. Nothing goes to the review list.
-- 3. Open "name-only match" review items and 'ambiguous' agent mentions are settled again with these rules and closed.

-- 1. The '2.29' stamp -----------------------------------------------------------------------------------------------------
do $$
declare d text;
begin
  d := pg_get_viewdef('public.audit_summary'::regclass, true);
  d := replace(d, 'ARRAY[''2.14''::text, ''2.15''::text, ''2.19''::text, ''2.21''::text, ''2.25''::text]',
                  'ARRAY[''2.14''::text, ''2.15''::text, ''2.19''::text, ''2.21''::text, ''2.25''::text, ''2.29''::text]');
  d := replace(d, 'WHEN a.spec_version = ''2.25''::text THEN r.rows_total = 57 AND r.category_rows = 7 AND r.item_rows = 32 AND r.ranking_rows = 18',
                  'WHEN a.spec_version = ''2.29''::text THEN r.rows_total = 57 AND r.category_rows = 7 AND r.item_rows = 31 AND r.ranking_rows = 19
                    WHEN a.spec_version = ''2.25''::text THEN r.rows_total = 57 AND r.category_rows = 7 AND r.item_rows = 32 AND r.ranking_rows = 18');
  d := replace(d, 'WHEN s.spec_version = ''2.25''::text THEN', 'WHEN s.spec_version = ANY (ARRAY[''2.25''::text, ''2.29''::text]) THEN');
  d := replace(d, 'spec_version = ''2.25''::text AND strong_listing', 'spec_version = ANY (ARRAY[''2.25''::text, ''2.29''::text]) AND strong_listing');
  if position('''2.29''' in d) = 0 then raise exception 'audit_summary: 2.29 not added'; end if;
  execute 'create or replace view public.audit_summary as ' || d;
end $$;

alter table public.audits drop constraint if exists audits_v214_harness_only_check;
alter table public.audits add constraint audits_v214_harness_only_check check (
  spec_version <> all (array['2.14', '2.15', '2.19', '2.21', '2.25', '2.29'])
  or (lower(btrim(vendor)) = 'ai sharc' and lower(btrim(product)) = 'harness' and audit_role = 'raw'
      and consolidated_from = '[]'::jsonb));

do $$
declare d text;
begin
  d := pg_get_functiondef('public.load_audit_bundle(jsonb)'::regprocedure);
  d := replace(d, 'if ver = ''2.25'' then
        want := array[57, 7, 32, 18];', 'if ver = ''2.29'' then
        want := array[57, 7, 31, 19];
      elsif ver = ''2.25'' then
        want := array[57, 7, 32, 18];');
  d := replace(d, '(''2.14'', ''2.15'', ''2.19'', ''2.21'', ''2.25'')', '(''2.14'', ''2.15'', ''2.19'', ''2.21'', ''2.25'', ''2.29'')');
  d := replace(d, 'case when ver = ''2.25'' then coalesce', 'case when ver in (''2.25'', ''2.29'') then coalesce');
  d := replace(d, 'case when ver = ''2.25'' and coalesce', 'case when ver in (''2.25'', ''2.29'') and coalesce');
  d := replace(d, 'not accepted (2.25, 2.21,', 'not accepted (2.29, 2.25, 2.21,');
  if position('array[57, 7, 31, 19]' in d) = 0 then raise exception 'load_audit_bundle: 2.29 not added'; end if;
  execute d;
end $$;

-- 2. Agent mentions without review -----------------------------------------------------------------------------------------
alter table public.agent_run_firms drop constraint if exists agent_run_firms_match_rung_check;
alter table public.agent_run_firms add constraint agent_run_firms_match_rung_check check (match_rung = any (array[
  'google place id', 'website', 'phone', 'name only', 'new firm', 'same agent-named firm', 'website + name',
  'website + area', 'phone + name', 'phone + area', 'name', 'name + area', 'name + audited record',
  'name + strongest record', 'name, phone or website differs', 'name, not settled', 'website + audited record',
  'phone + audited record']));

create or replace function public.match_agent_mention(p_name text, p_phone text, p_website text, p_place_id text,
                                                      p_town_zip text, p_trade text,
                                                      out firm_id text, out status text, out rung text, out candidate text)
returns record language plpgsql stable set search_path to 'public', 'pg_temp' as $function$
declare
  host text := public.website_host(nullif(p_website, '')); ph text := public.phone_digits(p_phone); nn text := public.normalise_firm_name(p_name);
  q_town text := nullif(btrim(split_part(coalesce(p_town_zip, ''), ',', 1)), ''); q_zip text := substring(coalesce(p_town_zip, '') from '(\d{5})');
  ids text[]; pick text[]; conflict boolean; exact boolean := true; in_area boolean; audited boolean;
begin
  firm_id := null; status := null; rung := null; candidate := null;
  if nullif(p_place_id, '') is not null then
    select array_agg(f.firm_id) into ids from firms f where f.google_place_id = p_place_id;
    if coalesce(array_length(ids, 1), 0) = 1 then firm_id := ids[1]; status := 'matched'; rung := 'google place id'; return; end if;
  end if;
  -- Step 1: website, then phone (any of the firm's numbers).
  for i in 1..2 loop
    if i = 1 and host is null then continue; end if;
    if i = 2 and ph is null then continue; end if;
    if i = 1 then select array_agg(f.firm_id) into ids from firms f where public.website_host(f.website_url) = host;
    else select array_agg(distinct x.fid) into ids from (select f.firm_id fid from firms f where public.phone_digits(f.unique_primary_phone) = ph union select p.firm_id from firm_phones p where p.phone = ph) x;
    end if;
    if coalesce(array_length(ids, 1), 0) = 1 then firm_id := ids[1]; status := 'matched'; rung := case i when 1 then 'website' else 'phone' end; return;
    elsif coalesce(array_length(ids, 1), 0) > 1 then
      select array_agg(f.firm_id) into pick from firms f where f.firm_id = any(ids) and public.normalise_firm_name(f.name) = nn;
      if coalesce(array_length(pick, 1), 0) = 1 then firm_id := pick[1]; status := 'matched'; rung := case i when 1 then 'website + name' else 'phone + name' end; return; end if;
      select array_agg(f.firm_id) into pick from firms f where f.firm_id = any(coalesce(nullif(pick, '{}'), ids)) and (lower(f.town) = lower(q_town) or f.town_zip like '%' || q_zip || '%' or f.firm_zip = q_zip);
      if coalesce(array_length(pick, 1), 0) = 1 then firm_id := pick[1]; status := 'matched'; rung := case i when 1 then 'website + area' else 'phone + area' end; return; end if;
      -- one firm's location records: the one with a current official audit for this area (v2.29 step 3)
      select array_agg(distinct o.firm_id) into pick from audits o
       where o.firm_id = any(ids) and o.town_zip = p_town_zip and o.spec_version in ('2.25', '2.29');
      if coalesce(array_length(pick, 1), 0) = 1 then firm_id := pick[1]; status := 'matched'; rung := case i when 1 then 'website + audited record' else 'phone + audited record' end; return; end if;
    end if;
  end loop;
  -- Records with the name (or, failing that, a name alias).
  select array_agg(f.firm_id order by f.firm_id) into ids from firms f where public.normalise_firm_name(f.name) = nn and nn <> ''
     and (p_trade is null or f.trade is null or lower(f.trade) = lower(p_trade)) and coalesce(f.firm_status, '') not ilike 'permanently closed%';
  if coalesce(array_length(ids, 1), 0) = 0 then
    exact := false;
    select array_agg(f.firm_id order by f.firm_id) into ids from firms f
     where replace(public.normalise_firm_name(f.name), ' ', '') = any(public.firm_name_aliases(p_name))
       and (f.website_url is not null or f.unique_primary_phone is not null or f.google_place_id is not null or f.meta_place_id is not null)
       and (p_trade is null or f.trade is null or lower(f.trade) = lower(p_trade)) and coalesce(f.firm_status, '') not ilike 'permanently closed%';
    if coalesce(array_length(ids, 1), 0) = 0 then return; end if;
  end if;
  if array_length(ids, 1) = 1 then candidate := ids[1]; rung := 'name';
  else
    -- Step 2: the record in the searched area.
    select array_agg(f.firm_id) into pick from firms f where f.firm_id = any(ids) and (lower(f.town) = lower(q_town) or f.town_zip like '%' || q_zip || '%' or f.firm_zip = q_zip);
    if coalesce(array_length(pick, 1), 0) = 1 then candidate := pick[1]; rung := 'name + area';
    else
      ids := coalesce(nullif(pick, '{}'), ids);
      -- Step 3: the record with a current official audit for this area; then the record with the most identifiers.
      select array_agg(distinct o.firm_id) into pick from audits o
       where o.firm_id = any(ids) and o.town_zip = p_town_zip and o.spec_version in ('2.25', '2.29');
      if coalesce(array_length(pick, 1), 0) = 1 then candidate := pick[1]; rung := 'name + audited record';
      else
        select f.firm_id into candidate from firms f where f.firm_id = any(coalesce(nullif(pick, '{}'), ids))
         order by ((f.google_place_id is not null)::int + (f.website_url is not null)::int
                   + (f.unique_primary_phone is not null)::int + (f.meta_place_id is not null)::int) desc, f.firm_id limit 1;
        rung := 'name + strongest record';
      end if;
    end if;
  end if;
  -- Step 4: the agent's phone or website differs from the record's.
  select (ph is not null and exists (select 1 from firm_phones p where p.firm_id = candidate) and not exists (select 1 from firm_phones p where p.firm_id = candidate and p.phone = ph))
      or (host is not null and f.website_url is not null and public.website_host(f.website_url) <> host)
    into conflict from firms f where f.firm_id = candidate;
  if conflict then
    select (lower(f.town) = lower(q_town) or f.town_zip like '%' || q_zip || '%' or f.firm_zip = q_zip) into in_area from firms f where f.firm_id = candidate;
    audited := exists (select 1 from audits o where o.firm_id = candidate and o.town_zip = p_town_zip and o.spec_version in ('2.25', '2.29'));
    if exact and (coalesce(in_area, false) or audited) then
      firm_id := candidate; status := 'matched'; rung := 'name, phone or website differs'; return;
    end if;
    -- Step 5: not settled — kept unlinked for the firm lookup, never the review list.
    status := 'unmatched'; rung := 'name, not settled'; return;
  end if;
  firm_id := candidate; status := 'matched';
end; $function$;

revoke all on function public.match_agent_mention(text, text, text, text, text, text) from public, anon, authenticated;
grant execute on function public.match_agent_mention(text, text, text, text, text, text) to service_role;

-- 3. Settle the open name-only mentions again and close their review items -----------------------------------------------
with m as (
  select arf.run_id, arf.position, x.*
  from agent_run_firms arf join agent_runs r using (run_id),
       lateral public.match_agent_mention(arf.name_as_given, arf.phone_as_given, arf.website_as_given, null,
                                          r.town_zip, split_part(r.query_id, '-', 1)) x
  where arf.match_status = 'ambiguous'
)
update agent_run_firms a
   set firm_id = m.firm_id, match_status = coalesce(m.status, 'unmatched'), match_rung = coalesce(m.rung, 'name, not settled'),
       matched_firm = (select name from firms where firm_id = m.firm_id)
  from m where a.run_id = m.run_id and a.position = m.position;

update firm_review_queue q
   set status = 'resolved', resolved_at = now(), resolved_by = 'Spec v2.29 matching rules (no review)',
       resolution = case when exists (select 1 from agent_run_firms a
                                       where 'agent_run_firms ' || a.run_id || ' position ' || a.position = q.source
                                         and a.firm_id is not null) then 'linked' else 'not linked' end,
       note = coalesce(q.note || ' ', '') || coalesce((select 'Spec v2.29: linked to ' || a.firm_id || ' (' || a.match_rung || ').'
                                from agent_run_firms a
                               where 'agent_run_firms ' || a.run_id || ' position ' || a.position = q.source and a.firm_id is not null),
                             'Spec v2.29: kept unlinked for the firm lookup (step 5).')
 where q.status = 'open' and q.reason = 'name-only match';
