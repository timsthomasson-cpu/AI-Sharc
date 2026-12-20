-- Spec v2.32 (Tim 2026-12-20: "yes", then "1. yes 2. show me the list"; draft claude/spec-v2.32-draft-shared-phones.md).
-- A phone shared by differently named firms never decides a match or a merge. Test database only.
--
-- 1. firms.phone_check: 'listings disagree: ...' when the website cannot be read and Google and Meta show different
--    phones (set by orchestrator/load_phones.py after each audit load); such a firm's phones decide no match.
-- 2. phone_holders(phone) / phone_is_shared(phone): the firms holding a phone (main phone or firm_phones, any source;
--    records merged into another firm left out); shared = held by firms with different normalised names.
-- 3. view shared_phones: each shared phone with the firms holding it (for review).
-- 4. match_agent_mention(): the phone rung skips shared or flagged phones, and needs the name or the website to
--    agree, the names to share a word that says which firm it is, or the agent to have given no website.
--    Otherwise unchanged from v2.29.

alter table public.firms add column if not exists phone_check text;
comment on column public.firms.phone_check is
  'Spec v2.32: listings disagree on the phone while the website cannot be read; neither number decides a match.';

create or replace function public.phone_holders(p_phone text) returns setof text language sql stable
set search_path to 'public', 'pg_temp' as $f$
  with h as (select f.firm_id from firms f where public.phone_digits(f.unique_primary_phone) = public.phone_digits(p_phone)
             union select p.firm_id from firm_phones p where p.phone = public.phone_digits(p_phone))
  select h.firm_id from h join firms f using (firm_id) where coalesce(f.notes, '') !~ 'Merged into [a-z0-9-]+'
$f$;

create or replace function public.phone_is_shared(p_phone text) returns boolean language sql stable
set search_path to 'public', 'pg_temp' as $f$
  select count(distinct public.normalise_firm_name(f.name)) > 1
    from firms f where f.firm_id in (select public.phone_holders(p_phone))
$f$;

create or replace function public.names_share_word(a text, b text) returns boolean language sql immutable
set search_path to 'public', 'pg_temp' as $f$
  -- Spec v2.32: two names share a word that says which firm it is (not a trade, place or legal word),
  -- e.g. 'Flat-Out Building Services' and 'Flat-Out Plumbing HVAC & Restoration' ('flat', 'out').
  select exists (
    select 1 from regexp_split_to_table(public.normalise_firm_name(a), '[^a-z0-9]+') w
     where length(w) > 1 and w = any(regexp_split_to_array(public.normalise_firm_name(b), '[^a-z0-9]+'))
       and w <> all (array['ac','air','conditioning','heating','cooling','hvac','and','repair','repairs','service','services',
                           'plumbing','electric','electrical','mechanical','company','co','inc','llc','systems','the','of',
                           'houston','tx','texas','pro','pros','expert','experts','home','installation','installers','heat',
                           'refrigeration','duct','contractor','contractors','a','c','htx'])
  )
$f$;

create or replace view public.shared_phones as
  with ph as (select phone from firm_phones union select public.phone_digits(unique_primary_phone) from firms
               where public.phone_digits(unique_primary_phone) is not null)
  select ph.phone, array_agg(f.firm_id order by f.firm_id) firm_ids, array_agg(f.name order by f.firm_id) names
    from ph join firms f on f.firm_id in (select public.phone_holders(ph.phone))
   group by ph.phone
  having count(distinct public.normalise_firm_name(f.name)) > 1;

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
    else
      -- Spec v2.32: a shared phone (held by differently named firms) or one flagged 'listings disagree' never decides.
      if public.phone_is_shared(ph) then continue; end if;
      select array_agg(h) into ids from public.phone_holders(ph) h;
      -- Spec v2.32: a phone match needs the name, or the website, to agree; or the agent gave no website.
      if coalesce(array_length(ids, 1), 0) = 1 then
        if exists (select 1 from firms f where f.firm_id = ids[1] and f.phone_check is not null) then continue; end if;
        if not exists (select 1 from firms f where f.firm_id = ids[1]
                         and (public.normalise_firm_name(f.name) = nn
                              or replace(public.normalise_firm_name(f.name), ' ', '') = any(public.firm_name_aliases(p_name))
                              or host is null
                              or public.website_host(f.website_url) = host
                              or public.names_share_word(f.name, p_name))) then
          continue;
        end if;
      end if;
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
revoke all on function public.phone_holders(text) from public, anon, authenticated;
revoke all on function public.phone_is_shared(text) from public, anon, authenticated;
grant execute on function public.phone_holders(text) to service_role;
grant execute on function public.phone_is_shared(text) to service_role;
revoke all on public.shared_phones from anon, authenticated;
revoke all on function public.names_share_word(text, text) from public, anon, authenticated;
grant execute on function public.names_share_word(text, text) to service_role;
