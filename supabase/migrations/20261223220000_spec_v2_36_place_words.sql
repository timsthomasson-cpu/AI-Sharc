-- Spec v2.36 amendment (Tim 2026-12-23, "fix Houston only rules"): the towns AI Sharc runs shopping queries in, and
-- their metro cities, are place words when an agent's answer is matched to a firm, as Houston already was.
--   1. is_generic_name(): "San Antonio AC Repair" is a generic name, so only an identical name counts.
--      Before: it scored 0.93 against "San Antonio Air Conditioning Heating", enough to link the wrong firm.
--   2. match_confidence(): a firm named "Smith Air San Antonio" is also compared as "Smith Air", as for Houston.
--   3. match_agent_mention(): generic firm names are skipped in the word search (stored words, for speed).
-- "san antonio" and "fort worth" count as whole phrases only: "Worth Air" and "San Marcos Air" are not place names here.

create or replace function public.search_place_words() returns text[]
language sql immutable set search_path to 'public', 'pg_temp' as $$
  select array['houston', 'plano', 'dallas', 'brenham', 'nacogdoches', 'san antonio', 'fort worth']
$$;
revoke all on function public.search_place_words() from public, anon, authenticated;
grant execute on function public.search_place_words() to service_role;

create or replace function public.is_generic_name(p_name text) returns boolean
language sql immutable set search_path to 'public', 'pg_temp' as $$
  select public.core_words(regexp_replace(coalesce(p_name, ''), '\m(san\s+antonio|fort\s+worth|ft\.?\s+worth)\M', 'houston', 'gi'))
         <@ (public.search_place_words() || array['tx', 'texas', 'htx'])
$$;

do $mig$
declare d text; a text; b text;
begin
  d := pg_get_functiondef('public.match_confidence(text,text,text,text,text,text,text)'::regprocedure);
  a := $s$if tf.place is distinct from 'houston' then$s$;
  b := $s$if not coalesce(tf.place = any(public.search_place_words()), false) then$s$;
  if strpos(d, b) = 0 then
    if strpos(d, a) = 0 then raise exception 'match_confidence: text to change not found'; end if;
    execute replace(d, a, b);
  end if;
  d := pg_get_functiondef('public.match_agent_mention(text,text,text,text,text,text)'::regprocedure);
  a := $s$and not (g.name_words <@ array['houston', 'tx', 'texas', 'htx'])$s$;
  b := $s$and not (g.name_words <@ array['houston', 'tx', 'texas', 'htx', 'plano', 'dallas', 'brenham', 'nacogdoches', 'san', 'antonio', 'fort', 'worth'])$s$;
  if strpos(d, b) = 0 then
    if strpos(d, a) = 0 then raise exception 'match_agent_mention: text to change not found'; end if;
    execute replace(d, a, b);
  end if;
end $mig$;
