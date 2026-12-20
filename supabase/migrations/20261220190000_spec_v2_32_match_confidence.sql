-- Spec v2.32 (Tim 2026-12-20: "yes"; "1. yes 2. show me the list"; then, on the reworked rules, "yes. do not include
-- toll free and VOIP when determining lead numbers"; draft claude/spec-v2.32-draft-shared-phones.md, revised).
-- Two records, or an agent mention and a firm, are linked or merged only at 70% confidence or more. Test database only.
--
-- 1. firms.phone_check: 'listings disagree: ...' (set by orchestrator/load_phones.py after each audit load).
-- 2. identifying_words(name): the words of a name that say which firm it is -- not trade, legal or marketing words,
--    and not a Texas place name (public.tx_place_names; one-, two- and three-word places, e.g. 'spring branch').
-- 3. phone_holders(phone); phone_lead_signals(phone) -> the signs that a phone is a shared or lead number:
--      shared            held by firms with different normalised names
--      not on own site   a holder's website was read and does not show it
--      no websites       none of its holders has a website
--      agent names       agents gave it under names that are not the same firm (no shared identifying word)
--    A phone that is shared, or shows two or more of the signs, counts nothing (phone_counts()).
--    Toll-free and VoIP are not signs (Tim 2026-12-20). View lead_phones lists them for review.
-- 4. match_confidence(...): the evidence for one candidate firm, combined as 1 - prod(1 - p):
--      same Google place ID 95; same website 85; the agent's name is the website address 80; same street
--      address 80; same name and town (or a name unique in the list) 75; same name elsewhere 50; a phone that
--      counts 70; a name variant unique in the list 70; otherwise a shared identifying word 40.
--    Caps: the agent's website differs and the names share neither the name nor an identifying word -> 30;
--    both street addresses known and different -> 40 (branches), unless the same Google place ID.
-- 5. match_agent_mention(): every candidate (place ID, website, phone holders, name, alias) is scored; the best at
--    70 or more is linked (ties: the query's area, then an audit for the area, then the most identifiers);
--    otherwise the mention stays unlinked ('name, not settled') for the firm lookup.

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

create or replace function public.identifying_words(p_name text) returns text[] language plpgsql stable
set search_path to 'public', 'pg_temp' as $f$
declare
  w text[] := regexp_split_to_array(public.normalise_firm_name(p_name), ' +');
  keep boolean[]; n int; i int; k int; out text[] := '{}';
  generic text[] := array['ac','air','conditioning','conditioner','heating','heat','cooling','cool','hvac','and','repair','repairs',
    'service','services','plumbing','electric','electrical','mechanical','company','co','inc','llc','corp','ltd','systems',
    'system','the','of','a','c','pro','pros','expert','experts','home','homes','installation','installations','installers',
    'refrigeration','duct','ducts','contractor','contractors','best','top','local','emergency','24','7','247','near','me',
    'affordable','quality','reliable','tx','texas','usa','directory','listing','residential','commercial','solutions',
    'comfort','climate','energy','building','buildings','group','enterprises','solutions'];
begin
  -- 'h town' -> 'htown', 'a 1' kept apart: a single letter is joined to the word after it ('H-Town', 'J-Rod').
  w := regexp_split_to_array(regexp_replace(public.normalise_firm_name(p_name), '(^| )([a-z]) ([a-z]{2,})', '\1\2\3', 'g'), ' +');
  n := coalesce(array_length(w, 1), 0);
  if n = 0 or w = '{""}' then return out; end if;
  keep := array_fill(true, array[n]);
  -- Texas place names, longest first (three, two, then one word).
  for k in reverse 3..1 loop
    i := 1;
    while i + k - 1 <= n loop
      if keep[i] and exists (select 1 from tx_place_names t where t.name_norm = array_to_string(w[i:i + k - 1], ' ')) then
        for j in i..i + k - 1 loop keep[j] := false; end loop;
      end if;
      i := i + 1;
    end loop;
  end loop;
  for i in 1..n loop
    if keep[i] and length(w[i]) > 1 and not (w[i] = any(generic)) and w[i] !~ '^\d+$' then out := out || w[i]; end if;
  end loop;
  return out;
end; $f$;

-- Each firm's identifying words, kept on the record (indexed) so the name-variant check is quick.
alter table public.firms add column if not exists name_words text[];
update public.firms set name_words = public.identifying_words(name);
create index if not exists firms_name_words_idx on public.firms using gin (name_words);
create or replace function public.firms_name_words_trg() returns trigger language plpgsql
set search_path to 'public', 'pg_temp' as $t$
begin new.name_words := public.identifying_words(new.name); return new; end; $t$;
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
           and not (public.identifying_words(a) && public.identifying_words(b)) then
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
  nn text := public.normalise_firm_name(p_name);
  q_town text := nullif(btrim(split_part(coalesce(p_town_zip, ''), ',', 1)), ''); q_zip text := substring(coalesce(p_town_zip, '') from '(\d{5})');
  miss float := 1.0; r text[] := '{}'; name_eq boolean; ident boolean; same_place boolean := false; cap int := 100;
  in_area boolean; unique_name boolean; sk text := public.street_key(p_address); fk text;
  aw text[]; fw text[]; variant boolean; dom text;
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
  name_eq := nn <> '' and (public.normalise_firm_name(f.name) = nn
             or replace(public.normalise_firm_name(f.name), ' ', '') = any(public.firm_name_aliases(p_name)));
  if name_eq then
    in_area := lower(coalesce(f.town, '')) = lower(coalesce(q_town, '#')) or coalesce(f.town_zip, '') like '%' || coalesce(q_zip, '#') || '%'
               or f.firm_zip = q_zip;
    unique_name := (select count(*) from firms g where public.normalise_firm_name(g.name) = public.normalise_firm_name(f.name)
                      and coalesce(g.notes, '') !~ 'Merged into [a-z0-9-]+') = 1;
    if coalesce(in_area, false) or unique_name then miss := miss * 0.25; r := r || 'same name and area'::text;
    else miss := miss * 0.50; r := r || 'same name, other area'::text; end if;
  end if;
  ident := not name_eq and public.identifying_words(p_name) && public.identifying_words(f.name);
  -- A name variant: one name's identifying words all appear in the other's ('NBL Air Conditioning' and 'NBL Air
  -- Conditioning and Heating'), and no other firm in the list has those words.
  aw := public.identifying_words(p_name); fw := public.identifying_words(f.name);
  variant := not name_eq and cardinality(aw) > 0 and cardinality(fw) > 0 and (aw <@ fw or fw <@ aw)
             and (select count(*) from firms g where g.name_words @> (case when cardinality(aw) <= cardinality(fw) then aw else fw end)
                    and coalesce(g.notes, '') !~ 'Merged into [a-z0-9-]+'
                    and coalesce(g.firm_status, '') <> 'directory listing') = 1;
  if variant then miss := miss * 0.30; r := r || 'name variant, unique in the list'::text;
  elsif ident then miss := miss * 0.60; r := r || 'shared identifying word'::text; end if;
  -- The agent's name is the firm's website address ('Spring Branch AC' and springbranchac.com).
  dom := split_part(public.website_host(f.website_url), '.', 1);
  if not name_eq and dom is not null and length(dom) > 4
     and (replace(nn, ' ', '') = dom or regexp_replace(nn, '\s+(houston|tx|texas)$', '') <> nn and replace(regexp_replace(nn, '\s+(houston|tx|texas)$', ''), ' ', '') = dom
          or dom = any(public.firm_name_aliases(p_name))) then
    miss := miss * 0.20; r := r || 'name is the website address'::text;
  end if;
  if ph is not null and f.phone_check is null and f.firm_id in (select public.phone_holders(ph)) then
    if public.phone_counts(ph) then miss := miss * 0.30; r := r || 'same phone'::text;
    else r := r || 'same phone, but a shared or lead number (counts 0)'::text; end if;
  end if;
  if host is not null and f.website_url is not null and public.website_host(f.website_url) <> host and not name_eq and not ident and not variant then
    cap := least(cap, 30); r := r || 'name and website disagree (cap 30)'::text;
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
revoke all on function public.identifying_words(text) from public, anon, authenticated;
revoke all on function public.phone_holders(text) from public, anon, authenticated;
revoke all on function public.phone_lead_signals(text) from public, anon, authenticated;
revoke all on function public.phone_counts(text) from public, anon, authenticated;
grant execute on function public.identifying_words(text), public.phone_holders(text), public.phone_lead_signals(text),
                          public.phone_counts(text) to service_role;
revoke all on public.lead_phones from anon, authenticated;
