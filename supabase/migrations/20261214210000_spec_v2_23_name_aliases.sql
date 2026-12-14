-- Spec v2.23 (decided by Tim 2026-12-14; draft claude/spec-v2.23-draft-name-aliases.md, "approved"). Test database only.
-- 1. firm_name_aliases(): the parts of an agent's name (whole, outside brackets, inside brackets, each side of ' / ',
--    before a colon), each normalised (s.6.6) with spaces removed.
-- 2. match_agent_mention(): when no firm has the whole normalised name, the aliases are compared with identified firms
--    (website, phone or place ID), same trade, not permanently closed; then the v2.22 area tie-break and conflict check.
-- 3. One-time: unidentified agent-named records that match exactly one identified firm by alias are merged into it
--    (mentions, review items, Meta matches repointed; their identity-not-confirmed audits dropped; logged in
--    staging.firm_merges); unlinked name-only mentions are matched again.

create or replace function public.firm_name_aliases(p_name text)
returns text[] language sql immutable as $$
  select coalesce(array_agg(distinct replace(public.normalise_firm_name(a), ' ', '')) filter (where coalesce(btrim(a), '') <> ''
                                                                                          and public.normalise_firm_name(a) <> ''), '{}')
  from unnest(array[p_name,
                    regexp_replace(p_name, '\(.*?\)', '', 'g'),
                    substring(p_name from '\((.*?)\)'),
                    split_part(p_name, ' / ', 1),
                    nullif(split_part(p_name, ' / ', 2), ''),
                    split_part(p_name, ':', 1)]) a
$$;

create index if not exists firms_compact_name_expr_idx on public.firms (replace(public.normalise_firm_name(name), ' ', ''));

create or replace function public.match_agent_mention(p_name text, p_phone text, p_website text, p_place_id text,
                                                      p_town_zip text, p_trade text,
                                                      out firm_id text, out status text, out rung text, out candidate text)
language plpgsql stable
set search_path = public, pg_temp
as $fn$
declare
  host text := public.website_host(nullif(p_website, ''));
  ph   text := public.phone_digits(p_phone);
  nn   text := public.normalise_firm_name(p_name);
  q_town text := nullif(btrim(split_part(coalesce(p_town_zip, ''), ',', 1)), '');
  q_zip  text := substring(coalesce(p_town_zip, '') from '(\d{5})');
  ids text[];
  pick text[];
  conflict boolean;
begin
  firm_id := null; status := null; rung := null; candidate := null;

  -- rung 1: Google place ID
  if nullif(p_place_id, '') is not null then
    select array_agg(f.firm_id) into ids from firms f where f.google_place_id = p_place_id;
    if coalesce(array_length(ids, 1), 0) = 1 then
      firm_id := ids[1]; status := 'matched'; rung := 'google place id'; return;
    end if;
  end if;

  -- rungs 2 and 3: website, then phone (any of the firm's numbers); several -> name, then area
  for i in 1..2 loop
    if i = 1 and host is null then continue; end if;
    if i = 2 and ph is null then continue; end if;
    if i = 1 then
      select array_agg(f.firm_id) into ids from firms f where public.website_host(f.website_url) = host;
    else
      select array_agg(distinct x.fid) into ids from (
        select f.firm_id fid from firms f where public.phone_digits(f.unique_primary_phone) = ph
        union select p.firm_id from firm_phones p where p.phone = ph) x;
    end if;
    if coalesce(array_length(ids, 1), 0) = 1 then
      firm_id := ids[1]; status := 'matched'; rung := case i when 1 then 'website' else 'phone' end; return;
    elsif coalesce(array_length(ids, 1), 0) > 1 then
      select array_agg(f.firm_id) into pick from firms f where f.firm_id = any(ids) and public.normalise_firm_name(f.name) = nn;
      if coalesce(array_length(pick, 1), 0) = 1 then
        firm_id := pick[1]; status := 'matched'; rung := case i when 1 then 'website + name' else 'phone + name' end; return;
      end if;
      select array_agg(f.firm_id) into pick from firms f
       where f.firm_id = any(coalesce(nullif(pick, '{}'), ids))
         and (lower(f.town) = lower(q_town) or f.town_zip like '%' || q_zip || '%' or f.firm_zip = q_zip);
      if coalesce(array_length(pick, 1), 0) = 1 then
        firm_id := pick[1]; status := 'matched'; rung := case i when 1 then 'website + area' else 'phone + area' end; return;
      end if;
    end if;
  end loop;

  -- name: firms with the same normalised name, same trade, not permanently closed
  select array_agg(f.firm_id order by f.firm_id) into ids from firms f
   where public.normalise_firm_name(f.name) = nn and nn <> ''
     and (p_trade is null or f.trade is null or f.trade = p_trade)
     and coalesce(f.firm_status, '') not ilike 'permanently closed%';
  if coalesce(array_length(ids, 1), 0) = 0 then
    -- v2.23 name aliases: each part of the name, compared without spaces, against identified firms only
    select array_agg(f.firm_id order by f.firm_id) into ids from firms f
     where replace(public.normalise_firm_name(f.name), ' ', '') = any(public.firm_name_aliases(p_name))
       and (f.website_url is not null or f.unique_primary_phone is not null or f.google_place_id is not null or f.meta_place_id is not null)
       and (p_trade is null or f.trade is null or f.trade = p_trade)
       and coalesce(f.firm_status, '') not ilike 'permanently closed%';
    if coalesce(array_length(ids, 1), 0) = 0 then
      return;                                      -- no match: the caller adds a new agent-named firm
    end if;
  end if;
  if array_length(ids, 1) > 1 then
    select array_agg(f.firm_id) into pick from firms f
     where f.firm_id = any(ids)
       and (lower(f.town) = lower(q_town) or f.town_zip like '%' || q_zip || '%' or f.firm_zip = q_zip);
    if coalesce(array_length(pick, 1), 0) = 1 then candidate := pick[1]; rung := 'name + area';
    else candidate := ids[1]; status := 'ambiguous'; rung := 'name only'; return;
    end if;
  else
    candidate := ids[1]; rung := 'name';
  end if;

  -- a phone or website given that conflicts with the named firm -> review queue
  select (ph is not null and exists (select 1 from firm_phones p where p.firm_id = candidate)
                         and not exists (select 1 from firm_phones p where p.firm_id = candidate and p.phone = ph))
      or (host is not null and f.website_url is not null and public.website_host(f.website_url) <> host)
    into conflict from firms f where f.firm_id = candidate;
  if conflict then
    status := 'ambiguous'; rung := 'name only'; return;
  end if;
  firm_id := candidate; status := 'matched';
end;
$fn$;

-- 3. One-time fold of unidentified agent-named records ----------------------------------------------------------
create table if not exists staging.firm_merges (merged_at timestamptz default now(), canonical text, merged text,
  merged_record jsonb, dropped_audits jsonb, note text);
do $$
declare r record; o firms%rowtype; dropped jsonb;
begin
  for r in
    select u.firm_id oid, (array_agg(i.firm_id))[1] cid
    from firms u
    join firms i on replace(public.normalise_firm_name(i.name), ' ', '') = any(public.firm_name_aliases(u.name))
     and i.firm_id <> u.firm_id
     and (i.website_url is not null or i.unique_primary_phone is not null or i.google_place_id is not null or i.meta_place_id is not null)
     and coalesce(i.trade, 'HVAC') = coalesce(u.trade, 'HVAC') and coalesce(i.firm_status, '') not ilike 'permanently closed%'
    where u.website_url is null and u.unique_primary_phone is null and u.google_place_id is null and u.meta_place_id is null
      and u.discovery_source like '% shopping query %'
    group by u.firm_id having count(distinct i.firm_id) = 1
  loop
    select * into o from firms where firm_id = r.oid;
    select coalesce(jsonb_agg(audit_id), '[]') into dropped from audits where firm_id = r.oid;
    insert into staging.firm_merges (canonical, merged, merged_record, dropped_audits, note)
    values (r.cid, r.oid, to_jsonb(o), dropped, 'Spec v2.23 name alias: unidentified agent-named record merged into the identified firm.');
    delete from audits where firm_id = r.oid;
    update firms set merged_from = coalesce(merged_from, '[]'::jsonb) || jsonb_build_array(r.oid),
                     notes = concat_ws(' | ', notes, format('%s agent spelling "%s" merged into this record (Spec v2.23)', current_date, o.name))
     where firm_id = r.cid;
    update agent_run_firms set firm_id = r.cid, matched_firm = (select name from firms where firm_id = r.cid), match_rung = 'name' where firm_id = r.oid;
    update firm_review_queue set firm_id = r.cid where firm_id = r.oid;
    update firm_review_queue set candidate_firm_id = r.cid where candidate_firm_id = r.oid;
    update staging.meta_places set matched_firm_id = r.cid where matched_firm_id = r.oid;
    delete from firm_phones where firm_id = r.oid;
    delete from firms where firm_id = r.oid;
  end loop;
end $$;

with q as (
  select a.run_id, a.position, m.firm_id, m.status, m.rung
  from public.agent_run_firms a join public.agent_runs r on r.run_id = a.run_id
  cross join lateral public.match_agent_mention(a.name_as_given, a.phone_as_given, a.website_as_given, null, r.town_zip,
            case split_part(r.query_id, '-', 1) when 'hvac' then 'HVAC' when 'plumbing' then 'Plumbing'
              when 'electrical' then 'Electrical' when 'roofing' then 'Roofing' end) m
  where a.firm_id is null and a.match_rung = 'name only'
), upd as (
  update public.agent_run_firms a set firm_id = q.firm_id, match_status = 'matched', match_rung = q.rung,
         matched_firm = (select name from public.firms where firm_id = q.firm_id)
  from q where q.status = 'matched' and a.run_id = q.run_id and a.position = q.position
  returning a.run_id, a.position, q.firm_id
)
update public.firm_review_queue rq set status = 'resolved', resolution = 'linked', candidate_firm_id = upd.firm_id,
       resolved_by = 'Spec v2.23 rule', resolved_at = now(),
       note = coalesce(rq.note, '') || ' Resolved by the Spec v2.23 name-alias rule (Tim).'
from upd where rq.status = 'open' and rq.source = 'agent_run_firms ' || upd.run_id || ' position ' || upd.position;
