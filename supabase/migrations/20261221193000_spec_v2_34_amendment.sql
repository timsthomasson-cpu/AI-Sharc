-- Amendment to Spec v2.34 (approved by Tim 2026-12-21: "yes"), after the first v2.34 re-check (4 wrong links:
-- Atlas, Dalton, Master AC -> Heights, Turbo; Tim confirmed A&A -> A&A Mechanical Services, Edco -> Edco Mechanical and
-- Mission AC ... Manvel -> Mission AC's Manvel record). Still only when name_rule() = 'v2.34'.
-- 1. A close name (score 0.75 to 0.90) counts 60% (40% in another metro): it links only with a phone, website or place ID.
-- 2. A record with exactly the agent's name wins a tie (equal confidence) between audited records, or between records
--    with no audit, over records with a close name; it never overrides stronger evidence such as a phone or website, and
--    never moves a mention from an audited record to a name-only record (found in the second and third re-check runs).
-- 3. When a record's ZIP and its town are in different metros, the town decides (Atlas Ac Repair LLC: Houston address,
--    ZIP field 78249).
-- 4. A place name at the end of the agent's name (Manvel, South Houston, The Heights), and 'Houston' at the end of the
--    firm's name, is set aside before the names are scored, and breaks ties toward the record whose town, ZIP or website page names that place.

create or replace function public.trailing_place(p_name text, out base text, out place text)
returns record language plpgsql stable set search_path to 'public', 'pg_temp' as $f$
declare w text[]; n int; k int; cand text; legal text[] := array['llc','inc','co','corp','ltd','company','tx','texas'];
begin
  base := p_name; place := null;
  w := regexp_split_to_array(btrim(regexp_replace(lower(coalesce(p_name, '')), '[^a-z0-9 ]', ' ', 'g')), ' +');
  n := cardinality(w);
  while n > 0 and w[n] = any(legal) loop n := n - 1; end loop;
  for k in reverse 3..1 loop
    continue when n - k < 2;
    cand := array_to_string(w[n - k + 1:n], ' ');
    if exists (select 1 from public.tx_place_names t where t.name_norm = cand and t.kind in ('city', 'alias')) then
      place := regexp_replace(cand, '^the ', '');
      base := array_to_string(w[1:n - k], ' ');
      return;
    end if;
  end loop;
end; $f$;

create or replace function public.metro_of(p_firm_id text) returns text language sql stable
set search_path to 'public', 'pg_temp' as $f$
  select case
           when public.name_rule() = 'v2.34' and f.firm_zip is not null and tm is not null and left(f.firm_zip, 2) <> tm then tm
           else left(coalesce(f.firm_zip, substring(f.town_zip from '\d{5}'),
                              (select t.zip from tx_place_names t where t.name_norm = lower(f.town) and t.kind = 'city' order by t.zip limit 1)), 2)
         end
    from firms f
         cross join lateral (select left(coalesce((select t.zip from tx_place_names t where t.name_norm = lower(f.town) and t.kind = 'city'
                                                    order by t.zip limit 1), substring(f.town_zip from '\d{5}')), 2) tm) x
   where f.firm_id = p_firm_id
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
  v234 boolean := public.name_rule() = 'v2.34'; ns float; tp record; tf record;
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
  if v234 then
    -- a trailing place is set aside on the agent's name, and a trailing 'Houston' on the firm's ('Comfort Star AC Repair' = 'Comfort Star AC Repair Houston')
    tp := public.trailing_place(p_name); tf := public.trailing_place(f.name);
    if tf.place is distinct from 'houston' then tf.base := f.name; tf.place := null; end if;  -- on the firm's name only 'Houston' is set aside: 'South Houston' names a location
    if not gen and public.normalise_firm_name(coalesce(tp.base, p_name)) <> ''  -- a generic name still counts only when identical
       and public.normalise_firm_name(coalesce(tp.base, p_name)) = public.normalise_firm_name(coalesce(tf.base, f.name)) then name_eq := true; end if;
    ns := case when name_eq then 1.0 when gen then 0
               else greatest(public.name_score(p_name, f.name),
                             case when tp.place is not null or tf.place is not null
                                  then public.name_score(coalesce(tp.base, p_name), coalesce(tf.base, f.name)) else 0 end) end;
    if ns >= 0.90 then
      related := true;
      if same_metro then miss := miss * 0.15; r := r || ('same name (score ' || round(ns::numeric, 2) || '), same metro')::text;
      else miss := miss * 0.50; r := r || ('same name (score ' || round(ns::numeric, 2) || '), other metro')::text; end if;
    elsif gen then
      r := r || 'generic name (possible directory listing): only an identical name counts'::text;
    elsif ns >= 0.75 then
      related := true;
      if same_metro then miss := miss * 0.40; r := r || ('close name (score ' || round(ns::numeric, 2) || '), same metro (60)')::text;
      else miss := miss * 0.60; r := r || ('close name (score ' || round(ns::numeric, 2) || '), other metro (40)')::text; end if;
    elsif ns >= 0.60 then
      related := true;
      if same_metro then miss := miss * 0.50; r := r || ('a shared distinctive word (score ' || round(ns::numeric, 2) || ')')::text;
      else miss := miss * 0.70; r := r || ('a shared distinctive word (score ' || round(ns::numeric, 2) || '), other metro')::text; end if;
    end if;
  else
    at := public.name_tokens(p_name); ft := public.name_tokens(f.name);
    inside := cardinality(at) > 0 and cardinality(ft) > 0 and (at <@ ft or ft <@ at);
    if name_eq or (not gen and cardinality(aw) > 0 and array_to_string(aw, '') = array_to_string(fw, '')
                   and (inside or cardinality(aw) >= 2)) then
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

create or replace function public.match_agent_mention(p_name text, p_phone text, p_website text, p_place_id text,
                                                      p_town_zip text, p_trade text,
                                                      out firm_id text, out status text, out rung text, out candidate text)
returns record language plpgsql stable set search_path to 'public', 'pg_temp' as $function$
declare
  host text := public.website_host(nullif(p_website, '')); ph text := public.phone_digits(p_phone); nn text := public.normalise_firm_name(p_name);
  q_town text := nullif(btrim(split_part(coalesce(p_town_zip, ''), ',', 1)), ''); q_zip text := substring(coalesce(p_town_zip, '') from '(\d{5})');
  best record; cw text[] := public.core_words(p_name); gen boolean := public.is_generic_name(p_name);
  al text[] := public.firm_name_aliases(p_name);
  v234 boolean := public.name_rule() = 'v2.34';
  tp record := public.trailing_place(p_name);
  nb text := case when v234 and tp.place is not null then public.normalise_firm_name(tp.base) else null end;
  rare text[] := case when public.name_rule() = 'v2.34' and not gen then
                   (select coalesce(array_agg(w), '{}') from unnest(public.stf_tokens(p_name)) w
                     where coalesce((select df from public.firm_name_word_weights x where x.word = w), 0) between 1 and 30)
                 else '{}' end;
begin
  firm_id := null; status := null; rung := null; candidate := null;
  with c as (
    select g.firm_id from firms g where nullif(p_place_id, '') is not null and g.google_place_id = p_place_id
    union select g.firm_id from firms g where host is not null and public.website_host(g.website_url) = host
    union select h from public.phone_holders(ph) h where ph is not null
    union select g.firm_id from firms g where nn <> '' and public.normalise_firm_name(g.name) = nn
    union select g.firm_id from firms g where nb <> '' and public.normalise_firm_name(g.name) = nb
    union select g.firm_id from firms g where replace(public.normalise_firm_name(g.name), ' ', '') = any(al)
          and (g.website_url is not null or g.unique_primary_phone is not null or g.google_place_id is not null or g.meta_place_id is not null)
    union select g.firm_id from firms g where not gen and cardinality(cw) > 0
          and (g.name_words @> cw or g.name_words <@ cw) and cardinality(g.name_words) > 0
          and not (g.name_words <@ array['houston', 'tx', 'texas', 'htx'])
    union select g.firm_id from firms g where cardinality(rare) > 0 and g.stf_words && rare
  ), s as (
    select c.firm_id, x.confidence, x.reasons,
           case when v234 then public.name_score(p_name, g.name) else 0 end ns,
           (v234 and (public.normalise_firm_name(g.name) = nn or public.normalise_firm_name(g.name) = nb)) exact,
           (v234 and tp.place is not null and (lower(coalesce(g.town, '')) = tp.place
              or lower(coalesce(g.website_url, '')) like '%' || replace(tp.place, ' ', '-') || '%'
              or exists (select 1 from tx_place_names t where t.name_norm in (tp.place, 'the ' || tp.place)
                           and t.kind = 'city' and t.zip in (g.firm_zip, substring(g.town_zip from '\d{5}'))))) place_hit,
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
  select * into best from s
   order by confidence desc,
            (case when v234 then audited else coalesce(in_area, false) end) desc,   -- v2.34: an audited record first
            coalesce(exact, false) desc, coalesce(place_hit, false) desc, coalesce(in_area, false) desc,
            audited desc, ids desc, ns desc, firm_id
   limit 1;
  if best.firm_id is null then return; end if;
  candidate := best.firm_id;
  if best.confidence >= 70 then
    firm_id := best.firm_id; status := 'matched'; rung := left('confidence ' || best.confidence || ': ' || best.reasons, 200);
  else
    status := 'unmatched'; rung := 'name, not settled';
  end if;
end; $function$;

revoke all on function public.trailing_place(text) from public, anon, authenticated;
grant execute on function public.trailing_place(text) to service_role;
