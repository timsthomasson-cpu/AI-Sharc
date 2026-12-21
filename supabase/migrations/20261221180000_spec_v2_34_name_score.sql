-- Spec v2.34 (approved by Tim 2026-12-21: "approve v2.34"; draft claude/spec-v2.34-draft-name-score.md).
-- The name evidence in the 70% match rule uses a standard soft TF-IDF name score (Cohen, Ravikumar and Fienberg 2003):
-- words weighted by their rarity across the firm list (inverse document frequency), words compared with Jaro-Winkler
-- (0.90 or more counts), score = weighted overlap 0..1. Bands: 0.90+ same name (85 / 50 other metro), 0.75-0.90 close
-- (75 / 40), 0.60-0.75 shared distinctive word (50 / 30), below 0.60 unrelated. Everything else is unchanged.
--
-- Switch-over: the new rule is used only when match_settings.name_rule = 'v2.34' (or the session setting
-- aisharc.name_rule = 'v2.34', used by the re-check). This migration leaves name_rule at 'v2.32', so nothing moves
-- until Tim has seen the re-check list (Spec v2.34 point 4).

create table if not exists public.match_settings (key text primary key, value text not null);
insert into public.match_settings (key, value) values ('name_rule', 'v2.32') on conflict (key) do nothing;
alter table public.match_settings enable row level security;

create or replace function public.name_rule() returns text language sql stable
set search_path to 'public', 'pg_temp' as $f$
  select coalesce(nullif(current_setting('aisharc.name_rule', true), ''),
                  (select value from public.match_settings where key = 'name_rule'), 'v2.32')
$f$;

-- Words of a name for the score: lower case, & = and, A/C = AC = air conditioning, services = service, heating = heat,
-- plumbing = plumb, legal words and TX / Texas dropped, single letters joined to the next word (h town -> htown),
-- Houston's nicknames read as houston.
create or replace function public.stf_tokens(p_name text) returns text[] language plpgsql immutable
set search_path to 'public', 'pg_temp' as $f$
declare s text := lower(coalesce(p_name, '')); w text; buf text := ''; out text[] := '{}';
begin
  s := replace(replace(s, '&', ' and '), '’', '''');
  s := regexp_replace(s, '''s\M', 's', 'g');
  s := regexp_replace(s, '\ma/c\M', 'ac', 'g');
  s := regexp_replace(s, '\m(air conditioning|airconditioning)\M', 'ac', 'g');
  s := regexp_replace(s, '\mheating\M', 'heat', 'g');
  s := regexp_replace(s, '\mservices\M', 'service', 'g');
  s := regexp_replace(s, '\mplumbing\M', 'plumb', 'g');
  s := regexp_replace(s, '\m(space city|bayou city|clutch city|h[ -]?town)\M', 'houston', 'g');
  s := regexp_replace(s, '[^a-z0-9 ]', ' ', 'g');
  foreach w in array regexp_split_to_array(btrim(s), ' +') loop
    continue when w = '' or w = any(array['inc','llc','co','corp','ltd','company','the','of','and','tx','texas']);
    if length(w) = 1 then buf := buf || w; continue; end if;
    if buf <> '' then
      if length(buf) = 1 then w := buf || w; else out := out || buf; end if;
      buf := '';
    end if;
    out := out || w;
  end loop;
  if buf <> '' then out := out || buf; end if;
  return out;
end; $f$;

create table if not exists public.firm_name_word_weights (word text primary key, df int not null);
alter table public.firm_name_word_weights enable row level security;

create or replace function public.refresh_firm_name_word_weights() returns void language sql
set search_path to 'public', 'pg_temp' as $f$
  delete from public.firm_name_word_weights;
  insert into public.firm_name_word_weights (word, df)
  select w, count(distinct firm_id) from public.firms, unnest(public.stf_tokens(name)) w group by w;
  insert into public.match_settings (key, value) values ('name_words_firms', (select count(*)::text from public.firms))
  on conflict (key) do update set value = excluded.value;
$f$;

create or replace function public.name_word_weight(p_word text) returns float language sql stable
set search_path to 'public', 'pg_temp' as $f$
  select ln(((select value::float from public.match_settings where key = 'name_words_firms') + 1)
            / (coalesce((select df from public.firm_name_word_weights where word = p_word), 0) + 1))
$f$;

-- Jaro-Winkler similarity (prefix weight 0.1, up to 4 letters, applied when Jaro > 0.7, as in RapidFuzz).
create or replace function public.jaro_winkler(a text, b text) returns float language plpgsql immutable
set search_path to 'public', 'pg_temp' as $f$
declare la int := length(a); lb int := length(b); md int; am bool[]; bm bool[]; m int := 0; t int := 0;
        i int; j int; k int := 1; jaro float; p int := 0;
begin
  if a = b then return 1.0; end if;
  if la = 0 or lb = 0 then return 0.0; end if;
  md := greatest(greatest(la, lb) / 2 - 1, 0);
  am := array_fill(false, array[la]); bm := array_fill(false, array[lb]);
  for i in 1..la loop
    for j in greatest(1, i - md)..least(lb, i + md) loop
      if not bm[j] and substr(a, i, 1) = substr(b, j, 1) then am[i] := true; bm[j] := true; m := m + 1; exit; end if;
    end loop;
  end loop;
  if m = 0 then return 0.0; end if;
  for i in 1..la loop
    if am[i] then
      while not bm[k] loop k := k + 1; end loop;
      if substr(a, i, 1) <> substr(b, k, 1) then t := t + 1; end if;
      k := k + 1;
    end if;
  end loop;
  jaro := (m::float / la + m::float / lb + (m - t / 2)::float / m) / 3;
  if jaro > 0.7 then
    while p < least(4, la, lb) and substr(a, p + 1, 1) = substr(b, p + 1, 1) loop p := p + 1; end loop;
    jaro := jaro + p * 0.1 * (1 - jaro);
  end if;
  return jaro;
end; $f$;

create or replace function public.soft_tfidf(a text[], b text[]) returns float language plpgsql stable
set search_path to 'public', 'pg_temp' as $f$
declare w text; u text; na float := 0; nb float := 0; s float := 0; best float; bw float; wa float; jw float;
begin
  if cardinality(a) = 0 or cardinality(b) = 0 then return 0; end if;
  select sqrt(sum(public.name_word_weight(x) ^ 2)) into na from (select distinct x from unnest(a) x) q;
  select sqrt(sum(public.name_word_weight(x) ^ 2)) into nb from (select distinct x from unnest(b) x) q;
  if coalesce(na, 0) = 0 or coalesce(nb, 0) = 0 then return 0; end if;
  for w in select distinct x from unnest(a) x loop
    best := 0; bw := 0;
    for u in select distinct x from unnest(b) x loop
      jw := public.jaro_winkler(w, u);
      if jw > best then best := jw; bw := public.name_word_weight(u); end if;
    end loop;
    if best >= 0.90 then s := s + public.name_word_weight(w) * bw * best; end if;
  end loop;
  return least(1.0, s / (na * nb));
end; $f$;

-- The name score: the whole names, and each part of a name split at a slash or brackets; the best pair counts.
create or replace function public.name_score(p_a text, p_b text) returns float language sql stable
set search_path to 'public', 'pg_temp' as $f$
  with va as (select public.stf_tokens(x) t from unnest(array[p_a] || regexp_split_to_array(coalesce(p_a, ''), '[/()]')) x),
       vb as (select public.stf_tokens(x) t from unnest(array[p_b] || regexp_split_to_array(coalesce(p_b, ''), '[/()]')) x)
  select coalesce(max(public.soft_tfidf(va.t, vb.t)), 0) from va, vb where cardinality(va.t) > 0 and cardinality(vb.t) > 0
$f$;

-- Firm-name words kept on the record, for finding candidates by a rare word.
alter table public.firms add column if not exists stf_words text[];
create or replace function public.firms_name_words_trg() returns trigger language plpgsql
set search_path to 'public', 'pg_temp' as $f$
begin new.name_words := public.core_words(new.name); new.stf_words := public.stf_tokens(new.name); return new; end; $f$;
update public.firms set stf_words = public.stf_tokens(name);
create index if not exists firms_stf_words_gin on public.firms using gin (stf_words);
select public.refresh_firm_name_word_weights();

-- Word weights follow the firm list: refreshed after any statement that adds, removes or renames firms.
create or replace function public.firms_word_weights_trg() returns trigger language plpgsql
set search_path to 'public', 'pg_temp' as $f$
begin perform public.refresh_firm_name_word_weights(); return null; end; $f$;
drop trigger if exists firms_word_weights_ins on public.firms;
drop trigger if exists firms_word_weights_del on public.firms;
drop trigger if exists firms_word_weights_upd on public.firms;
create trigger firms_word_weights_ins after insert on public.firms for each statement execute function public.firms_word_weights_trg();
create trigger firms_word_weights_del after delete on public.firms for each statement execute function public.firms_word_weights_trg();
create trigger firms_word_weights_upd after update of name on public.firms for each statement execute function public.firms_word_weights_trg();

create or replace function public.match_confidence(p_name text, p_phone text, p_website text, p_place_id text,
                                                   p_address text, p_town_zip text, p_firm_id text,
                                                   out confidence int, out reasons text)
returns record language plpgsql stable set search_path to 'public', 'pg_temp' as $f$
declare
  f record; host text := public.website_host(nullif(p_website, '')); ph text := public.phone_digits(p_phone);
  q_metro text := left(substring(coalesce(p_town_zip, '') from '\d{5}'), 2); f_metro text;
  miss float := 1.0; r text[] := '{}'; aw text[]; fw text[]; gen boolean; same_metro boolean; related boolean := false;
  same_place boolean := false; brand boolean := public.is_brand_website(host); same_street boolean := false; cap int := 100; sk text := public.street_key(p_address); fk text; dom text; name_eq boolean; at text[]; ft text[]; inside boolean;
  v234 boolean := public.name_rule() = 'v2.34'; ns float;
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
    -- Spec v2.34: the soft TF-IDF name score, in bands
    ns := case when name_eq then 1.0 when gen then 0 else public.name_score(p_name, f.name) end;
    if ns >= 0.90 then
      related := true;
      if same_metro then miss := miss * 0.15; r := r || ('same name (score ' || round(ns::numeric, 2) || '), same metro')::text;
      else miss := miss * 0.50; r := r || ('same name (score ' || round(ns::numeric, 2) || '), other metro')::text; end if;
    elsif gen then
      r := r || 'generic name (possible directory listing): only an identical name counts'::text;
    elsif ns >= 0.75 then
      related := true;
      if same_metro then miss := miss * 0.25; r := r || ('close name (score ' || round(ns::numeric, 2) || '), same metro')::text;
      else miss := miss * 0.60; r := r || ('close name (score ' || round(ns::numeric, 2) || '), other metro')::text; end if;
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
  -- Spec v2.34: also candidates sharing a rare word of the name (held by 30 firms or fewer)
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
    union select g.firm_id from firms g where replace(public.normalise_firm_name(g.name), ' ', '') = any(al)
          and (g.website_url is not null or g.unique_primary_phone is not null or g.google_place_id is not null or g.meta_place_id is not null)
    union select g.firm_id from firms g where not gen and cardinality(cw) > 0
          and (g.name_words @> cw or g.name_words <@ cw) and cardinality(g.name_words) > 0
          and not (g.name_words <@ array['houston', 'tx', 'texas', 'htx'])
    union select g.firm_id from firms g where cardinality(rare) > 0 and g.stf_words && rare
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

revoke all on function public.name_rule(), public.stf_tokens(text), public.refresh_firm_name_word_weights(),
  public.name_word_weight(text), public.jaro_winkler(text, text), public.soft_tfidf(text[], text[]),
  public.name_score(text, text), public.firms_word_weights_trg() from public, anon, authenticated;
grant execute on function public.name_rule(), public.stf_tokens(text), public.refresh_firm_name_word_weights(),
  public.name_word_weight(text), public.jaro_winkler(text, text), public.soft_tfidf(text[], text[]),
  public.name_score(text, text) to service_role;
