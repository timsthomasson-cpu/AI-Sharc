-- Spec v2.32, second amendment (approved by Tim 2026-12-20: "approve a second v2.32 amendment that fixes the four
-- mistakes in section 2"), after the re-check of 20 Dec. Three rule changes (the fourth case, A&A Air Conditioning, was
-- the rule working: the record it left is a San Antonio firm):
-- 1. A brand website, one whose address is held by firm records in two or more metros (aireserv.com,
--    onehourheatandair.com, ars.com), counts 0 as "same website"; the names, phone, place ID and address decide.
-- 2. A record in another metro (ZIP first two digits) is capped at 60 unless it shares the Google place ID or the street
--    address: the same name plus the name being its website address no longer links a Houston mention to a San Antonio
--    branch (ARS / Rescue Rooter, Polar-Air, One Hour Midland).
-- 3. 'service' and 'services' stay in the full-name words used for "one name inside the other", so 'All Systems ...'
--    is not inside 'All Service ...'.
create or replace function public.is_brand_website(p_host text) returns boolean language sql stable
set search_path to 'public', 'pg_temp' as $f$
  select p_host is not null and (select count(distinct public.metro_of(g.firm_id)) from firms g
           where public.website_host(g.website_url) = p_host and coalesce(g.notes, '') !~ 'Merged into [a-z0-9-]+') >= 2
$f$;

create or replace function public.name_tokens(p_name text) returns text[] language sql immutable
set search_path to 'public', 'pg_temp' as $f$
  -- the full name as words, with AC words unified and legal words and Houston / TX dropped, for 'one name inside the other'
  select coalesce(array_agg(w) filter (where w <> '' and not (w = any(array['inc','llc','co','corp','ltd','the','of','and',
                  'houston','tx','texas','company']))), '{}')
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
  same_place boolean := false; brand boolean := public.is_brand_website(host); same_street boolean := false; cap int := 100; sk text := public.street_key(p_address); fk text; dom text; name_eq boolean; at text[]; ft text[]; inside boolean;
begin
  select * into f from firms where firm_id = p_firm_id;
  if not found then confidence := 0; reasons := 'no such firm'; return; end if;
  if nullif(p_place_id, '') is not null and f.google_place_id = p_place_id then
    miss := miss * 0.05; r := r || 'same Google place ID'::text; same_place := true;
  end if;
  if host is not null and f.website_url is not null and public.website_host(f.website_url) = host then
    if brand then r := r || 'same website, but a brand website shared by locations in several metros (counts 0)'::text;
    else miss := miss * 0.15; r := r || 'same website'::text; end if;
  end if;
  fk := public.street_key(f.address);
  if sk is not null and fk is not null and sk = fk then miss := miss * 0.20; r := r || 'same street address'::text; same_street := true; end if;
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
  if not same_metro and not same_place and not same_street then
    cap := least(cap, 60); r := r || 'other metro, no Google place ID or street address in common (cap 60)'::text;
  end if;
  confidence := least(cap, round(100 * (1 - miss))::int);
  reasons := array_to_string(r, '; ');
end; $f$;

grant execute on function public.is_brand_website(text) to service_role;
revoke all on function public.is_brand_website(text) from public, anon, authenticated;
