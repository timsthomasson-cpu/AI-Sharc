-- Spec v2.34, tie-break (21 Dec 2026, found in the first re-check run before anything was switched on): with the name
-- score, several records can reach the same confidence (85 for 'same name'); after the query's area, an audit for it
-- and the number of identifiers (the v2.32 order, so duplicate records of one firm keep the record v2.32 chose), the
-- record whose name scores highest wins, before the firm ID. The name score is computed only when name_rule() = 'v2.34'.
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
           case when public.name_rule() = 'v2.34' then public.name_score(p_name, g.name) else 0 end ns,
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
  select * into best from s order by confidence desc, coalesce(in_area, false) desc, audited desc, ids desc, ns desc, firm_id limit 1;
  if best.firm_id is null then return; end if;
  candidate := best.firm_id;
  if best.confidence >= 70 then
    firm_id := best.firm_id; status := 'matched'; rung := left('confidence ' || best.confidence || ': ' || best.reasons, 200);
  else
    status := 'unmatched'; rung := 'name, not settled';
  end if;
end; $function$;
