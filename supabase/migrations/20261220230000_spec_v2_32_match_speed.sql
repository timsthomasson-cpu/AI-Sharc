-- Spec v2.32 amendment (20 Dec 2026), after the first full re-check:
-- 1. Speed: match_agent_mention computes the agent name's core words, generic flag and aliases once, so the candidate
--    query uses the indexes; two indexes for the phone checks (the re-check had hit the statement timeout).
-- 2. Accuracy: a shared core name alone was too loose ('Mission Air Conditioning & Plumbing' scored as the same name
--    as 'Mission Heating and Cooling'; 'Comfort Star AC Repair' as '5 Star Repair Services'). The same name now needs
--    one full name inside the other (name_tokens: AC words unified, legal words and Houston/TX dropped), or a core
--    name of two or more words; a single shared core word without that counts 50 (one name inside the other 75 -> 50).
--    Single letters together are one word ('A&M' -> 'am', 'T&M' -> 'tm'), before a letter is joined to the next word.
--    A phone that counts also lifts the 'names unrelated and websites differ' cap ('Flat-Out Building Services' and
--    'Flat-Out Plumbing HVAC & Restoration' share their phone).
create index if not exists agent_run_firms_phone_digits_idx on public.agent_run_firms (public.phone_digits(phone_as_given));
create index if not exists firm_phones_phone_idx on public.firm_phones (phone);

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
         regexp_replace(regexp_replace(regexp_replace(
           public.normalise_firm_name(regexp_replace(regexp_replace(coalesce(p_name, ''), '\(.*?\)', '', 'g'), '[''’]s\M', 's', 'g')),
           '(^| )([a-z]) ([a-z])(?= |$)', '\1\2\3', 'g'),      -- 'a m' -> 'am'
           '(^| )([a-z]{2}) ([a-z])(?= |$)', '\1\2\3', 'g'),   -- 'am x' -> 'amx' (three letters)
           '(^| )([a-z]) ([a-z]{2,})', '\1\2\3', 'g'),        -- 'h town' -> 'htown'
         ' +')) with ordinality t(w, o)
$f$;

create or replace function public.name_tokens(p_name text) returns text[] language sql immutable
set search_path to 'public', 'pg_temp' as $f$
  -- the full name as words, with AC words unified and legal words and Houston / TX dropped, for 'one name inside the other'
  select coalesce(array_agg(w) filter (where w <> '' and not (w = any(array['inc','llc','co','corp','ltd','the','of','and',
                  'houston','tx','texas','services','service','company']))), '{}')
  from unnest(regexp_split_to_array(regexp_replace(regexp_replace(regexp_replace(
         public.normalise_firm_name(regexp_replace(regexp_replace(coalesce(p_name, ''), '\(.*?\)', '', 'g'), '[''’]s\M', 's', 'g')),
         '\mair conditioning\M|\ma c\M', 'ac', 'g'), '\mairconditioning\M', 'ac', 'g'), '(^| )([a-z]) ([a-z]{2,})', '\1\2\3', 'g'), ' +')) w
$f$;

create or replace function public.match_confidence(p_name text, p_phone text, p_website text, p_place_id text,
                                                   p_address text, p_town_zip text, p_firm_id text,
                                                   out confidence int, out reasons text)
returns record language plpgsql stable set search_path to 'public', 'pg_temp' as $f$
declare
  f record; host text := public.website_host(nullif(p_website, '')); ph text := public.phone_digits(p_phone);
  q_metro text := left(substring(coalesce(p_town_zip, '') from '\d{5}'), 2); f_metro text;
  miss float := 1.0; r text[] := '{}'; aw text[]; fw text[]; gen boolean; same_metro boolean; related boolean := false;
  same_place boolean := false; cap int := 100; sk text := public.street_key(p_address); fk text; dom text; name_eq boolean; at text[]; ft text[]; inside boolean;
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
  at := public.name_tokens(p_name); ft := public.name_tokens(f.name);
  inside := cardinality(at) > 0 and cardinality(ft) > 0 and (at <@ ft or ft <@ at);
  if name_eq or (not gen and cardinality(aw) > 0 and array_to_string(aw, '') = array_to_string(fw, '')
                 and (inside or cardinality(aw) >= 2)) then
    -- the same name; or the same core name with one full name inside the other, or a core name of two or more words
    related := true;
    if same_metro then miss := miss * 0.15; r := r || 'same name, same metro'::text;
    else miss := miss * 0.50; r := r || 'same name, other metro'::text; end if;
  elsif gen then
    r := r || 'generic name (possible directory listing): only an identical name counts'::text;
  elsif cardinality(aw) > 0 and cardinality(fw) > 0 and (aw <@ fw or fw <@ aw) and inside then
    related := true;
    if same_metro then miss := miss * 0.25; r := r || 'one name inside the other, same metro'::text;
    else miss := miss * 0.60; r := r || 'one name inside the other, other metro'::text; end if;
  elsif cardinality(aw) > 0 and cardinality(fw) > 0 and (aw <@ fw or fw <@ aw) then
    miss := miss * 0.50; r := r || 'a shared core word only (50)'::text;
  end if;
  dom := split_part(public.website_host(f.website_url), '.', 1);
  if not gen and dom is not null and length(dom) > 4
     and (replace(public.normalise_firm_name(p_name), ' ', '') = dom or dom = any(public.firm_name_aliases(p_name))) then
    miss := miss * 0.20; r := r || 'the name is the website address'::text; related := true;
  end if;
  if ph is not null and f.phone_check is null and f.firm_id in (select public.phone_holders(ph)) then
    if public.phone_counts(ph) then miss := miss * 0.30; r := r || 'same phone'::text; related := true;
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
  best record; cw text[] := public.core_words(p_name); gen boolean := public.is_generic_name(p_name);
  al text[] := public.firm_name_aliases(p_name);
begin
  firm_id := null; status := null; rung := null; candidate := null;
  with c as (
    select g.firm_id from firms g where nullif(p_place_id, '') is not null and g.google_place_id = p_place_id
    union select g.firm_id from firms g where host is not null and public.website_host(g.website_url) = host
    union select h from public.phone_holders(ph) h where ph is not null
    union select g.firm_id from firms g where nn <> '' and public.normalise_firm_name(g.name) = nn
    union select g.firm_id from firms g where replace(public.normalise_firm_name(g.name), ' ', '') = any(al)
          and (g.website_url is not null or g.unique_primary_phone is not null or g.google_place_id is not null or g.meta_place_id is not null)
    union select g.firm_id from firms g where not gen and cardinality(cw) > 0
          and (g.name_words @> cw or g.name_words <@ cw) and cardinality(g.name_words) > 0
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


grant execute on function public.name_tokens(text) to service_role;
revoke all on function public.name_tokens(text) from public, anon, authenticated;
update public.firms set name_words = public.core_words(name);
