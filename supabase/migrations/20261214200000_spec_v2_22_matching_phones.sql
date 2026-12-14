-- Spec v2.22 (decided by Tim 2026-12-14; draft claude/spec-v2.22-draft.md, "v2.22 draft approved"). Test database only.
--
-- 1. firm_phones: every phone number known for a firm (its primary phone, and numbers from its listings and Meta place),
--    with the source and the date seen. For a firm with several locations one matching number is enough (Spec v2.22 §13).
-- 2. match_agent_mention(): the matching ladder for an agent mention (Spec v2.22 §13):
--      google place id -> website -> phone (any of the firm's numbers); several firms matching -> the one whose
--      normalised name also matches -> the one in the query's area; a mention with no phone and no website is linked
--      by name when exactly one firm (same trade, not permanently closed) has that normalised name, or exactly one in
--      the query's area; a phone or website that conflicts with the named firm -> review queue.
-- 3. load_shopping_query_return() uses it (otherwise unchanged).
-- 4. Open "name-only match" review items are matched again with the new rules; those that now match are linked and
--    the review item is resolved ("linked", resolved_by 'Spec v2.22 rule').
-- Audits are unchanged: v2.22 changes no Item, row or point, so new audits stay stamped spec_version '2.21'.

-- 1. Phone numbers ---------------------------------------------------------------------------------------------
create table if not exists public.firm_phones (
  firm_id    text not null references public.firms(firm_id) on delete cascade,
  phone      text not null,              -- 10 digits (public.phone_digits)
  source     text not null,              -- 'firm list', 'Meta place', 'website', 'Google listing', 'Yelp listing', ...
  first_seen date not null default current_date,
  last_seen  date not null default current_date,
  primary key (firm_id, phone, source)
);
create index if not exists firm_phones_phone_idx on public.firm_phones (phone);
alter table public.firm_phones enable row level security;
revoke all on public.firm_phones from anon, authenticated;

insert into public.firm_phones (firm_id, phone, source)
select firm_id, public.phone_digits(unique_primary_phone), 'firm list'
from public.firms where public.phone_digits(unique_primary_phone) is not null
on conflict do nothing;

insert into public.firm_phones (firm_id, phone, source)
select distinct m.matched_firm_id, m.phone_digits, 'Meta place'
from staging.meta_places m join public.firms f on f.firm_id = m.matched_firm_id
where m.phone_digits is not null and length(m.phone_digits) = 10
on conflict do nothing;

-- Expression indexes so the ladder does not scan the whole firm list for every mention.
create index if not exists firms_normalised_name_expr_idx on public.firms (public.normalise_firm_name(name));
create index if not exists firms_website_host_expr_idx on public.firms (public.website_host(website_url));
create index if not exists firms_phone_digits_expr_idx on public.firms (public.phone_digits(unique_primary_phone));

alter table public.agent_run_firms drop constraint if exists agent_run_firms_match_rung_check;
alter table public.agent_run_firms add constraint agent_run_firms_match_rung_check
  check (match_rung in ('google place id','website','phone','name only','new firm','same agent-named firm',
                        'website + name','website + area','phone + name','phone + area','name','name + area'));

-- 2. Matching ladder -------------------------------------------------------------------------------------------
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
    return;                                        -- no match: the caller adds a new agent-named firm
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

-- 3. Loader ----------------------------------------------------------------------------------------------------
create or replace function public.load_shopping_query_return(bundle jsonb)
returns jsonb
language plpgsql
set search_path = public, pg_temp
as $fn$
declare
  x jsonb; r jsonb; f jsonb; fname text; ts text; rid text; fid text; cand text; status text; rung text;
  host text; n int; trade text; m record;
  loaded jsonb := '[]'::jsonb; skipped jsonb := '[]'::jsonb; rejected jsonb := '[]'::jsonb;
begin
  for x in select * from jsonb_array_elements(bundle -> 'runs') loop
    fname := x ->> 'file'; r := x -> 'run'; ts := r ->> 'checked_at'; rid := r ->> 'run_id';
    if exists (select 1 from agent_runs where file_hash = x ->> 'file_hash')
       or exists (select 1 from agent_runs where run_id = rid) then
      skipped := skipped || jsonb_build_object('file', fname, 'reason', 'already loaded');
      continue;
    end if;
    begin
      if split_part(fname, '__', 4) <> replace(substr(ts,1,10),'-','') || 'T' || replace(substr(ts,12,8),':','') || replace(substr(ts,20),':','') then
        raise exception 'checked_at % does not match filename timestamp %', ts, split_part(fname, '__', 4);
      end if;
      if coalesce(r ->> 'prompt_version', '') = '' then
        raise exception 'prompt version missing';
      end if;
      trade := case split_part(r ->> 'query_id', '-', 1) when 'hvac' then 'HVAC' when 'plumbing' then 'Plumbing'
                 when 'electrical' then 'Electrical' when 'roofing' then 'Roofing' end;

      insert into agent_runs (run_id, vendor, product, agent_label, query, query_id, task_number, service, service_query, town_zip,
        checked_at, checked_at_text, model, tools_used, signed_in_account, fresh_session, repeat_number, session_state,
        auditor, source_file, file_hash, prompt_version, web_search_ran, sources_cited, ranked, ranking_basis, ranking_origin,
        follow_up, business_contacted, response_text, drive_file_id, extracted_by, observation_rows_status)
      values (rid, r ->> 'vendor', r ->> 'product', r ->> 'agent_label', r ->> 'query', r ->> 'query_id',
        (r ->> 'task_number')::int, r ->> 'service', r ->> 'service_query', r ->> 'town_zip', ts::timestamptz, ts,
        r ->> 'model', r ->> 'tools_used', r ->> 'signed_in_account', r ->> 'fresh_session', (r ->> 'repeat_number')::int,
        r ->> 'session_state', r ->> 'auditor', fname, x ->> 'file_hash', r ->> 'prompt_version', r ->> 'web_search_ran',
        r -> 'sources_cited', r ->> 'ranked', r ->> 'ranking_basis', r ->> 'ranking_origin', r ->> 'follow_up',
        r ->> 'business_contacted', r ->> 'response_text', r ->> 'drive_file_id', r ->> 'extracted_by', 'pending');

      for f in select * from jsonb_array_elements(x -> 'firms') loop
        host := public.website_host(nullif(f ->> 'website_as_given', ''));
        select * into m from public.match_agent_mention(f ->> 'name_as_given', f ->> 'phone_as_given', f ->> 'website_as_given',
                                                        f ->> 'google_place_id', r ->> 'town_zip', trade);
        fid := m.firm_id; status := m.status; rung := m.rung; cand := m.candidate;

        if fid is null and status is null then
          -- no firm of that name: the same agent-named firm (exact slug) or a new agent-named firm (Spec §13)
          fid := public.firm_slug(f ->> 'name_as_given');
          if exists (select 1 from firms where firm_id = fid and verification_status = 'unverified'
                       and discovery_source like '% shopping query %' and website_url is null and google_place_id is null) then
            status := 'matched'; rung := 'same agent-named firm';
          else
            select count(*) into n from firms where firm_id = fid;
            if n > 0 then fid := fid || '-' || substr(md5(rid || (f ->> 'name_as_given')), 1, 6); end if;
            insert into firms (firm_id, name, trade, website_url, unique_primary_phone, address, verification_status,
                               discovery_source, query, first_seen_date)
            values (fid, f ->> 'name_as_given', trade,
                    case when host is not null then f ->> 'website_as_given' end,
                    f ->> 'phone_as_given', f ->> 'address_as_given',
                    case when host is not null then 'verified' else 'unverified' end,
                    (r ->> 'vendor') || ' ' || (r ->> 'product') || ' shopping query ' || substr(ts, 1, 10),
                    r ->> 'service_query', substr(ts, 1, 10)::date);
            if public.phone_digits(f ->> 'phone_as_given') is not null then
              insert into firm_phones (firm_id, phone, source) values (fid, public.phone_digits(f ->> 'phone_as_given'), 'agent mention')
              on conflict do nothing;
            end if;
            status := 'matched'; rung := 'new firm';
          end if;
        end if;

        insert into agent_run_firms (run_id, position, name_as_given, figure_quoted, source_cited, notes, matched_firm, firm_id,
          match_status, section, cited_url, cited_own_domain, mention_type, total_firms_shown, turn,
          agent_rank, phone_as_given, address_as_given, website_as_given, rating_as_given, review_count_as_given, match_rung)
        values (rid, f ->> 'position', f ->> 'name_as_given', f ->> 'figure_quoted', f ->> 'source_cited', f ->> 'notes',
          (select name from firms where firm_id = fid), fid, status, coalesce(f ->> 'section', 'main'), f ->> 'cited_url',
          f ->> 'cited_own_domain', f ->> 'mention_type', jsonb_array_length(x -> 'firms'), coalesce((f ->> 'turn')::int, 0),
          (f ->> 'agent_rank')::int, f ->> 'phone_as_given', f ->> 'address_as_given', f ->> 'website_as_given',
          (f ->> 'rating_as_given')::numeric, (f ->> 'review_count_as_given')::int, rung);

        if status = 'ambiguous' then
          insert into firm_review_queue (firm_id, candidate_firm_id, source, reason, rung_tried, values_seen, note)
          values (null, cand, 'agent_run_firms ' || rid || ' position ' || (f ->> 'position'), 'name-only match',
                  'google place id, website, phone, name (Spec v2.22)',
                  jsonb_build_object('name_as_given', f ->> 'name_as_given', 'candidate_name', (select name from firms where firm_id = cand),
                                     'phone_as_given', f ->> 'phone_as_given', 'website_as_given', f ->> 'website_as_given'),
                  'Agent mention matches by name, but several firms share the name or its phone or website conflicts (Spec v2.22 §13).');
        end if;
      end loop;

      loaded := loaded || jsonb_build_object('file', fname, 'run_id', rid, 'firms', jsonb_array_length(x -> 'firms'));
    exception when others then
      rejected := rejected || jsonb_build_object('file', fname, 'reason', sqlerrm);
    end;
  end loop;
  return jsonb_build_object('loaded', jsonb_array_length(loaded), 'skipped', skipped, 'rejected', rejected, 'runs', loaded);
end;
$fn$;

revoke all on function public.load_shopping_query_return(jsonb) from public, anon, authenticated;
grant execute on function public.load_shopping_query_return(jsonb) to service_role;
revoke all on function public.match_agent_mention(text, text, text, text, text, text) from public, anon, authenticated;
grant execute on function public.match_agent_mention(text, text, text, text, text, text) to service_role;

-- 4. Match again every agent mention left unlinked as a name-only match (open review items, and those dropped in the
--    bulk clear of 2026-12-12), with the new rules. Mentions that now match are linked; their open review items are
--    resolved ("linked", resolved_by 'Spec v2.22 rule').
with q as (
  select a.run_id, a.position,
         (public.match_agent_mention(a.name_as_given, a.phone_as_given, a.website_as_given, null, r.town_zip,
            case split_part(r.query_id, '-', 1) when 'hvac' then 'HVAC' when 'plumbing' then 'Plumbing'
              when 'electrical' then 'Electrical' when 'roofing' then 'Roofing' end)).*
  from public.agent_run_firms a join public.agent_runs r on r.run_id = a.run_id
  where a.firm_id is null and a.match_rung = 'name only'
), upd as (
  update public.agent_run_firms a set firm_id = q.firm_id, match_status = 'matched', match_rung = q.rung,
         matched_firm = (select name from public.firms where firm_id = q.firm_id)
  from q where q.status = 'matched' and a.run_id = q.run_id and a.position = q.position
  returning a.run_id, a.position, q.firm_id
)
update public.firm_review_queue rq set status = 'resolved', resolution = 'linked', candidate_firm_id = upd.firm_id,
       resolved_by = 'Spec v2.22 rule', resolved_at = now(),
       note = coalesce(rq.note, '') || ' Resolved 2026-12-14 by the Spec v2.22 matching rules (Tim).'
from upd where rq.status = 'open' and rq.source = 'agent_run_firms ' || upd.run_id || ' position ' || upd.position;
