-- Spec v2.32 speed fix (20 Dec 2026, no change in behaviour): match_agent_mention computes the agent name's core
-- words, generic flag and aliases once, so the candidate query uses the indexes; and two indexes for the phone checks.
-- Found when the one-time re-check hit the statement timeout.
create index if not exists agent_run_firms_phone_digits_idx on public.agent_run_firms (public.phone_digits(phone_as_given));
create index if not exists firm_phones_phone_idx on public.firm_phones (phone);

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

