-- Spec v2.32, third amendment (approved by Tim 2026-12-21, "2. yes"): Houston's nicknames are place words, not firm
-- names. "Space City", "Bayou City", "Clutch City" and "H-Town" are read as "houston" before the core words are taken,
-- so a name whose only distinctive words are a nickname is generic and links only when identical
-- (Space City Mechanical is not Space City Air Solutions).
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
           regexp_replace(
             public.normalise_firm_name(regexp_replace(regexp_replace(coalesce(p_name, ''), '\(.*?\)', '', 'g'), '[''’]s\M', 's', 'g')),
             '\m(space city|bayou city|clutch city|h town|htown)\M', 'houston', 'g'),
           '(^| )([a-z]) ([a-z])(?= |$)', '\1\2\3', 'g'),
           '(^| )([a-z]{2}) ([a-z])(?= |$)', '\1\2\3', 'g'),
           '(^| )([a-z]) ([a-z]{2,})', '\1\2\3', 'g'),
         ' +')) with ordinality t(w, o)
$f$;

-- Refresh the stored core words used by the candidate index.
update public.firms set name = name where public.normalise_firm_name(name) ~ '\m(space city|bayou city|clutch city|h town|htown)\M';
