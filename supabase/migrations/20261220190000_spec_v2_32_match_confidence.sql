-- Spec v2.32 (Tim 2026-12-20: "yes"; "1. yes 2. show me the list"; "if we cannot have a 70% confidence they are the
-- same firm, we should not merge"; "yes. do not include toll free and VOIP when determining lead numbers"; and his
-- 50-pair check of 20 Dec: close names match; mind Houston against Dallas; generic names are directory listings).
-- An agent mention is linked, and two records are merged, only at 70% confidence or more. Test database only.
--
-- 1. firms.phone_check: 'listings disagree: ...' (set by orchestrator/load_phones.py after each audit load).
-- 2. core_words(name): the name without trade, legal and marketing words ('Comfort Star AC Repair Houston' ->
--    {star, houston}); place names are kept, because a place is often the firm's own name ('Bellaire', 'Heights').
--    is_generic_name(name): nothing left but Houston / TX / Texas ('AC Repair Houston', 'HVAC Services Houston, TX')
--    -- a directory-style name: the name never counts as evidence.
--    metro_of(firm): the first two digits of the firm's ZIP (77 Houston area, 75 Dallas, 76 Fort Worth ...).
-- 3. phone_holders / phone_lead_signals / phone_counts / view lead_phones: a phone counts nothing when it is shared
--    (held by differently named firms) or shows two or more signs (not on a holder's own site; no holder has a
--    website; agents give it under unrelated names). Toll-free and VoIP are not signs.
-- 4. match_confidence(...): evidence combined as 1 - prod(1 - p):
--      same Google place ID 95; same website 85; the name is the firm's website address 80; same street address 80;
--      the same name, or the same core name, 85 in the same metro, 50 in another; one core name inside the other
--      75 in the same metro, 40 in another; a phone that counts 70. A generic name counts only when identical.
--    Caps: names unrelated and the agent's website differs -> 30; both street addresses known and different -> 40.
-- 5. match_agent_mention(): every candidate (place ID, website, phone holders, name, alias, core name) is scored; the
--    best at 70 or more is linked (ties: the query's area, an audit for the area, the most identifiers); otherwise
--    the mention stays unlinked ('name, not settled') for the firm lookup.

alter table public.firms add column if not exists phone_check text;
comment on column public.firms.phone_check is
  'Spec v2.32: listings disagree on the phone while the website cannot be read; neither number decides a match.';
create index if not exists tx_place_names_name_norm_idx on public.tx_place_names (name_norm);

alter table public.agent_run_firms drop constraint if exists agent_run_firms_match_rung_check;
alter table public.agent_run_firms add constraint agent_run_firms_match_rung_check check (match_rung = any (array[
  'google place id', 'website', 'phone', 'name only', 'new firm', 'same agent-named firm', 'website + name',
  'website + area', 'phone + name', 'phone + area', 'name', 'name + area', 'name + audited record',
  'name + strongest record', 'name, phone or website differs', 'name, not settled', 'website + audited record',
  'phone + audited record']) or match_rung like 'confidence %');

create or replace function public.core_words(p_name text) returns text[] language sql immutable
set search_path to 'public', 'pg_temp' as $f$
  select coalesce(array_agg(w order by o) filter (where length(w) > 1 and w !~ '^\d+$' and not (w = any(array[
    'ac','air','conditioning','conditioner','heating','heat','cooling','cool','hvac','and','repair','repairs','service',
    'services','plumbing','electric','electrical','mechanical','company','co','inc','llc','corp','ltd','systems','system',
    'the','of','a','c','pro','pros','expert','experts','home','homes','installation','installations','installers',
    'refrigeration','duct','ducts','contractor','contractors','best','top','local','emergency','24','7','247','near','me',
    'affordable','quality','reliable','usa','directory','listing','listings','listed','as','generic','location',
    'residential','commercial','solutions','comfort','climate','energy','building','buildings','group','enterprises']))), '{}')
  from unnest(regexp_split_to_array(
         regexp_replace(public.normalise_firm_name(regexp_replace(regexp_replace(coalesce(p_name, ''), '\(.*?\)', '', 'g'), '[''’]s\M', 's', 'g')),
                        '(^| )([a-z]) ([a-z]{2,})', '\1\2\3', 'g'), ' +')) with ordinality t(w, o)
$f$;

create or replace function public.is_generic_name(p_name text) returns boolean language sql immutable
set search_path to 'public', 'pg_temp' as $f$
  select public.core_words(p_name) <@ array['houston', 'tx', 'texas', 'htx']
$f$;

create or replace function public.metro_of(p_firm_id text) returns text language sql stable
set search_path to 'public', 'pg_temp' as $f$
  select left(coalesce(f.firm_zip, substring(f.town_zip from '\d{5}'),
                       (select t.zip from tx_place_names t where t.name_norm = lower(f.town) and t.kind = 'city' order by t.zip limit 1)), 2)
    from firms f where f.firm_id = p_firm_id
$f$;

-- Each firm's core words, kept on the record (indexed) so candidates are found quickly.
alter table public.firms add column if not exists name_words text[];
update public.firms set name_words = public.core_words(name);
create index if not exists firms_name_words_idx on public.firms using gin (name_words);
create or replace function public.firms_name_words_trg() returns trigger language plpgsql
set search_path to 'public', 'pg_temp' as $t$
begin new.name_words := public.core_words(new.name); return new; end; $t$;
drop trigger if exists firms_name_words on public.firms;
create trigger firms_name_words before insert or update of name on public.firms
  for each row execute function public.firms_name_words_trg();

create or replace function public.phone_holders(p_phone text) returns setof text language sql stable
set search_path to 'public', 'pg_temp' as $f$
  with h as (select f.firm_id from firms f where public.phone_digits(f.unique_primary_phone) = public.phone_digits(p_phone)
             union select p.firm_id from firm_phones p where p.phone = public.phone_digits(p_phone))
  select h.firm_id from h join firms f using (firm_id) where coalesce(f.notes, '') !~ 'Merged into [a-z0-9-]+'
$f$;

create or replace function public.phone_lead_signals(p_phone text) returns text[] language plpgsql stable
set search_path to 'public', 'pg_temp' as $f$
declare ph text := public.phone_digits(p_phone); out text[] := '{}'; names text[]; a text; b text; found boolean := false;
begin
  if ph is null then return out; end if;
  if (select count(distinct public.normalise_firm_name(f.name)) from firms f where f.firm_id in (select public.phone_holders(ph))) > 1 then
    out := out || 'shared'::text;
  end if;
  if exists (select 1 from firms f where f.firm_id in (select public.phone_holders(ph))
               and exists (select 1 from firm_phones w where w.firm_id = f.firm_id and w.source = 'website')
               and not exists (select 1 from firm_phones w where w.firm_id = f.firm_id and w.source = 'website' and w.phone = ph)) then
    out := out || 'not on own site'::text;
  end if;
  if exists (select 1 from public.phone_holders(ph))
     and not exists (select 1 from firms f where f.firm_id in (select public.phone_holders(ph)) and f.website_url is not null) then
    out := out || 'no websites'::text;
  end if;
  select array_agg(distinct a.name_as_given) into names from agent_run_firms a where public.phone_digits(a.phone_as_given) = ph;
  if coalesce(array_length(names, 1), 0) > 1 then
    <<outer>>
    foreach a in array names loop
      foreach b in array names loop
        if a < b and public.normalise_firm_name(a) <> public.normalise_firm_name(b)
           and not (public.core_words(a) && public.core_words(b)) then
          found := true; exit outer;
        end if;
      end loop;
    end loop;
    if found then out := out || 'agent names'::text; end if;
  end if;
  return out;
end; $f$;

create or replace function public.phone_counts(p_phone text) returns boolean language sql stable
set search_path to 'public', 'pg_temp' as $f$
  select not ('shared' = any(s)) and coalesce(array_length(s, 1), 0) < 2 from (select public.phone_lead_signals(p_phone) s) x
$f$;

create or replace view public.lead_phones as
  with ph as (select distinct phone from firm_phones where phone ~ '^\d{10}$')
  select ph.phone, s.signals, (select array_agg(h order by h) from public.phone_holders(ph.phone) h) firm_ids
    from ph cross join lateral (select public.phone_lead_signals(ph.phone) signals) s
   where 'shared' = any(s.signals) or coalesce(array_length(s.signals, 1), 0) >= 2;

create or replace function public.street_key(p_address text) returns text language sql immutable as $f$
  -- '6607 Flintlock Rd, Houston, TX 77040' -> '6607 flintlock'
  select nullif(lower(substring(coalesce(p_address, '') from '^\s*(\d+\s+[A-Za-z0-9]+)')), '')
$f$;

create or replace function public.match_confidence(p_name text, p_phone text, p_website text, p_place_id text,
                                                   p_address text, p_town_zip text, p_firm_id text,
                                                   out confidence int, out reasons text)
returns record language plpgsql stable set search_path to 'public', 'pg_temp' as $f$
declare
  f record; host text := public.website_host(nullif(p_website, '')); ph text := public.phone_digits(p_phone);
  q_metro text := left(substring(coalesce(p_town_zip, '') from '\d{5}'), 2); f_metro text;
  miss float := 1.0; r text[] := '{}'; aw text[]; fw text[]; gen boolean; same_metro boolean; related boolean := false;
  same_place boolean := false; cap int := 100; sk text := public.street_key(p_address); fk text; dom text; name_eq boolean;
begin
  select * into f from firms where firm_id = p_firm_id;
  if not found then confidence := 0; reasons := 'no such firm'; return; end if;
  if nullif(p_place_id, '') is not null and f.google_place_id = p_place_id then
    miss := miss * 0.05; r := r || 'same Google place ID'::text; same_place := true;
  end if;
  if host is not null and f.website_url is not null and public.website_host(f.website_url) = host then
    miss := miss * 0.15; r := r || 'same website'::text;
  end if;
  fk := public.street_key(f.address);
  if sk is not null and fk is not null and sk = fk then miss := miss * 0.20; r := r || 'same street address'::text; end if;
  aw := public.core_words(p_name); fw := public.core_words(f.name);
  gen := public.is_generic_name(p_name) or public.is_generic_name(f.name);
  f_metro := public.metro_of(p_firm_id);
  same_metro := q_metro is null or f_metro is null or q_metro = f_metro;
  name_eq := public.normalise_firm_name(p_name) <> '' and (public.normalise_firm_name(f.name) = public.normalise_firm_name(p_name)
             or replace(public.normalise_firm_name(f.name), ' ', '') = any(public.firm_name_aliases(p_name)));
  if name_eq or (not gen and cardinality(aw) > 0 and array_to_string(aw, '') = array_to_string(fw, '')) then
    -- the same name (or the same core name written together, 'All Star' / 'Allstar'), generic or not
    related := true;
    if same_metro then miss := miss * 0.15; r := r || 'same name, same metro'::text;
    else miss := miss * 0.50; r := r || 'same name, other metro'::text; end if;
  elsif gen then
    r := r || 'generic name (possible directory listing): only an identical name counts'::text;
  elsif aw <@ fw and fw <@ aw then
    related := true;
    if same_metro then miss := miss * 0.15; r := r || 'same core name, same metro'::text;
    else miss := miss * 0.50; r := r || 'same core name, other metro'::text; end if;
  elsif aw <@ fw or fw <@ aw then
    related := true;
    if same_metro then miss := miss * 0.25; r := r || 'one name inside the other, same metro'::text;
    else miss := miss * 0.60; r := r || 'one name inside the other, other metro'::text; end if;
  end if;
  dom := split_part(public.website_host(f.website_url), '.', 1);
  if not gen and dom is not null and length(dom) > 4
     and (replace(public.normalise_firm_name(p_name), ' ', '') = dom or dom = any(public.firm_name_aliases(p_name))) then
    miss := miss * 0.20; r := r || 'the name is the website address'::text; related := true;
  end if;
  if ph is not null and f.phone_check is null and f.firm_id in (select public.phone_holders(ph)) then
    if public.phone_counts(ph) then miss := miss * 0.30; r := r || 'same phone'::text;
    else r := r || 'same phone, but a shared or lead number (counts 0)'::text; end if;
  end if;
  if host is not null and f.website_url is not null and public.website_host(f.website_url) <> host and not related then
    cap := least(cap, 30); r := r || 'names unrelated and websites differ (cap 30)'::text;
  end if;
  if sk is not null and fk is not null and sk <> fk and not same_place then
    cap := least(cap, 40); r := r || 'different street addresses (cap 40)'::text;
  end if;
  confidence := least(cap, round(100 * (1 - miss))::int);
  reasons := array_to_string(r, '; ');
end; $f$;

create or replace function public.match_agent_mention(p_name text, p_phone text, p_website text, p_place_id text,
                                                      p_town_zip text, p_trade text,
                                                      out firm_id text, out status text, out rung text, out candidate text)
returns record language plpgsql stable set search_path to 'public', 'pg_temp' as $function$
declare
  host text := public.website_host(nullif(p_website, '')); ph text := public.phone_digits(p_phone); nn text := public.normalise_firm_name(p_name);
  q_town text := nullif(btrim(split_part(coalesce(p_town_zip, ''), ',', 1)), ''); q_zip text := substring(coalesce(p_town_zip, '') from '(\d{5})');
  best record;
begin
  firm_id := null; status := null; rung := null; candidate := null;
  with c as (
    select g.firm_id from firms g where nullif(p_place_id, '') is not null and g.google_place_id = p_place_id
    union select g.firm_id from firms g where host is not null and public.website_host(g.website_url) = host
    union select h from public.phone_holders(ph) h where ph is not null
    union select g.firm_id from firms g where nn <> '' and public.normalise_firm_name(g.name) = nn
    union select g.firm_id from firms g where replace(public.normalise_firm_name(g.name), ' ', '') = any(public.firm_name_aliases(p_name))
          and (g.website_url is not null or g.unique_primary_phone is not null or g.google_place_id is not null or g.meta_place_id is not null)
    union select g.firm_id from firms g where not public.is_generic_name(p_name) and cardinality(public.core_words(p_name)) > 0
          and (g.name_words @> public.core_words(p_name) or g.name_words <@ public.core_words(p_name)) and cardinality(g.name_words) > 0
          and not (g.name_words <@ array['houston', 'tx', 'texas', 'htx'])
  ), s as (
    select c.firm_id, x.confidence, x.reasons,
           (lower(g.town) = lower(q_town) or g.town_zip like '%' || q_zip || '%' or g.firm_zip = q_zip) in_area,
           exists (select 1 from audits o where o.firm_id = c.firm_id and o.town_zip = p_town_zip) audited,
           ((g.google_place_id is not null)::int + (g.website_url is not null)::int + (g.unique_primary_phone is not null)::int
            + (g.meta_place_id is not null)::int) ids
      from c join firms g on g.firm_id = c.firm_id
           cross join lateral public.match_confidence(p_name, p_phone, p_website, p_place_id, null, p_town_zip, c.firm_id) x
     where coalesce(g.notes, '') !~ 'Merged into [a-z0-9-]+'
       and coalesce(g.firm_status, '') not ilike 'permanently closed%'
       and (p_trade is null or g.trade is null or lower(g.trade) = lower(p_trade))
  )
  select * into best from s order by confidence desc, coalesce(in_area, false) desc, audited desc, ids desc, firm_id limit 1;
  if best.firm_id is null then return; end if;
  candidate := best.firm_id;
  if best.confidence >= 70 then
    firm_id := best.firm_id; status := 'matched'; rung := left('confidence ' || best.confidence || ': ' || best.reasons, 200);
  else
    status := 'unmatched'; rung := 'name, not settled';
  end if;
end; $function$;

revoke all on function public.match_agent_mention(text, text, text, text, text, text) from public, anon, authenticated;
grant execute on function public.match_agent_mention(text, text, text, text, text, text) to service_role;
revoke all on function public.match_confidence(text, text, text, text, text, text, text) from public, anon, authenticated;
grant execute on function public.match_confidence(text, text, text, text, text, text, text) to service_role;
revoke all on function public.core_words(text), public.is_generic_name(text), public.metro_of(text) from public, anon, authenticated;
revoke all on function public.phone_holders(text) from public, anon, authenticated;
revoke all on function public.phone_lead_signals(text) from public, anon, authenticated;
revoke all on function public.phone_counts(text) from public, anon, authenticated;
grant execute on function public.core_words(text), public.is_generic_name(text), public.metro_of(text), public.phone_holders(text), public.phone_lead_signals(text),
                          public.phone_counts(text) to service_role;
revoke all on public.lead_phones from anon, authenticated;
