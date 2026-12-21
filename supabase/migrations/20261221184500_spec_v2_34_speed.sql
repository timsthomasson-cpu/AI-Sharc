-- Spec v2.34, speed (21 Dec 2026, before the score was switched on): the word weights of each name are read in one query
-- instead of one query per word and per comparison, so the re-check and the loaders do not time out. Same results.
create or replace function public.soft_tfidf(a text[], b text[]) returns float language plpgsql stable
set search_path to 'public', 'pg_temp' as $f$
declare n float := coalesce((select value::float from public.match_settings where key = 'name_words_firms'), 0);
        ua text[]; ub text[]; wa float[]; wb float[]; na float := 0; nb float := 0; s float := 0;
        best float; bw float; jw float; i int; j int;
begin
  if cardinality(a) = 0 or cardinality(b) = 0 then return 0; end if;
  select array_agg(x order by x), array_agg(ln((n + 1) / (coalesce(w.df, 0) + 1)) order by x) into ua, wa
    from (select distinct x from unnest(a) x) q left join public.firm_name_word_weights w on w.word = q.x;
  select array_agg(x order by x), array_agg(ln((n + 1) / (coalesce(w.df, 0) + 1)) order by x) into ub, wb
    from (select distinct x from unnest(b) x) q left join public.firm_name_word_weights w on w.word = q.x;
  for i in 1..cardinality(wa) loop na := na + wa[i] ^ 2; end loop;
  for j in 1..cardinality(wb) loop nb := nb + wb[j] ^ 2; end loop;
  if na = 0 or nb = 0 then return 0; end if;
  for i in 1..cardinality(ua) loop
    best := 0; bw := 0;
    for j in 1..cardinality(ub) loop
      jw := public.jaro_winkler(ua[i], ub[j]);
      if jw > best then best := jw; bw := wb[j]; end if;
    end loop;
    if best >= 0.90 then s := s + wa[i] * bw * best; end if;
  end loop;
  return least(1.0, s / (sqrt(na) * sqrt(nb)));
end; $f$;

-- A part of a name split at a slash or brackets counts only when it has two words or more: 'ACE/Accelerated
-- Controlled Environments' must not score 0.99 against 'Ace Comfort Air Conditioning' through its one-word part 'ACE'
-- (found in the first re-check run, 21 Dec 2026).
create or replace function public.name_score(p_a text, p_b text) returns float language sql stable
set search_path to 'public', 'pg_temp' as $f$
  with va as (select public.stf_tokens(x) t, x = p_a whole from unnest(array[p_a] || regexp_split_to_array(coalesce(p_a, ''), '[/()]')) x),
       vb as (select public.stf_tokens(x) t, x = p_b whole from unnest(array[p_b] || regexp_split_to_array(coalesce(p_b, ''), '[/()]')) x)
  select coalesce(max(public.soft_tfidf(va.t, vb.t)), 0) from va, vb
   where cardinality(va.t) > 0 and cardinality(vb.t) > 0
     and (va.whole or cardinality(va.t) >= 2) and (vb.whole or cardinality(vb.t) >= 2)
$f$;
