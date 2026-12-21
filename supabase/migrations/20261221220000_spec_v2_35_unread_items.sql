-- Spec v2.35 (approved by Tim 2026-12-21: "Should the total be scaled up to 100 over the points we could check? yes";
-- "Should an audit get no grade when more than 25 points couldn't be checked? yes"). Test database only.
--
-- 1. Items with an AI Sharc-side read gap (audit_rows.gap_side = 'aisharc', §4.3 rule 2b) are left out of the score on audits
--    stamped '2.35': total = points earned x 100 / points checked, rounded half up (the harness's scaled_total). audit_summary
--    derives points_earned, points_unchecked and points_checked (new columns at the end) from the Item rows and the v5 points;
--    total_points, the band, the grade and the eligible rank use the scaled total. Older stamps are unchanged.
-- 2. The unchecked limit (more than 25 points) is applied by the harness, which records the audit as unverified
--    (unverified_reason UNCHECKED-OVER-25); audit_summary already treats an unverified audit as not graded.
-- 3. '2.35' is accepted by the loader (57 rows, 7/31/19, as '2.29') and by the harness-only check.

create table if not exists public.item_points_v5 (
  item_code text primary key,
  points integer not null check (points >= 0)
);
comment on table public.item_points_v5 is 'Points allocation v5 (Spec v2.25 s.6; 31 Items from v2.29, C1.2 being S18). Used by audit_summary for the v2.35 scaled total.';
insert into public.item_points_v5 (item_code, points) values
  ('C1.1', 1), ('C1.4', 8), ('C2.1', 16), ('C2.2', 2), ('C2.3', 2), ('C2.4', 1), ('C2.5', 2), ('C2.6', 8), ('C2.7', 5),
  ('C2.8', 6), ('C3.1', 3), ('G6.1', 1), ('G6.2', 0), ('G6.3', 2), ('C3.3', 2), ('C4.2', 7), ('C4.3', 1), ('C4.4', 1),
  ('C4.5', 5), ('C4.6', 1), ('C5.1', 2), ('C5.2', 1), ('C5.3', 1), ('C6.1', 0), ('C6.2', 8), ('G1', 0), ('C7.1', 1),
  ('C7.2', 7), ('C7.3', 3), ('C7.4', 1), ('C7.5', 2)
on conflict (item_code) do update set points = excluded.points;
do $$ begin
  if (select sum(points) from public.item_points_v5) <> 100 or (select count(*) from public.item_points_v5) <> 31 then
    raise exception 'item_points_v5 must hold 31 Items totalling 100 points';
  end if;
end $$;
alter table public.item_points_v5 enable row level security;
revoke all on public.item_points_v5 from anon, authenticated;

-- 1. audit_summary ---------------------------------------------------------------------------------------------------------
do $$
declare d text; d0 text;
begin
  d := pg_get_viewdef('public.audit_summary'::regclass, true);
  d0 := d;
  d := replace(d, 'ARRAY[''2.14''::text, ''2.15''::text, ''2.19''::text, ''2.21''::text, ''2.25''::text, ''2.29''::text]',
                  'ARRAY[''2.14''::text, ''2.15''::text, ''2.19''::text, ''2.21''::text, ''2.25''::text, ''2.29''::text, ''2.35''::text]');
  d := replace(d, 'WHEN a.spec_version = ''2.29''::text THEN r.rows_total = 57',
                  'WHEN a.spec_version = ANY (ARRAY[''2.29''::text, ''2.35''::text]) THEN r.rows_total = 57');
  d := replace(d, 'ARRAY[''2.25''::text, ''2.29''::text]', 'ARRAY[''2.25''::text, ''2.29''::text, ''2.35''::text]');
  -- points of the Items not checked on AI Sharc's side
  d := regexp_replace(d, 'AS c21_passed\s+FROM audit_rows\s+GROUP BY audit_rows\.audit_id',
         'AS c21_passed,
            COALESCE(sum(ip.points) FILTER (WHERE audit_rows.row_type = ''Item''::text AND audit_rows.gap_side = ''aisharc''::text AND (audit_rows.result <> ALL (ARRAY[''Pass''::text, ''Pass with warning''::text]))), 0::bigint) AS points_unchecked
           FROM audit_rows
             LEFT JOIN item_points_v5 ip ON audit_rows.row_type = ''Item''::text AND ip.item_code = split_part(audit_rows.item, '' ''::text, 1)
          GROUP BY audit_rows.audit_id');
  -- the scaled total (half up, as the harness) replaces points_raw from s on; the earned points are kept
  d := replace(d, 'r.points_raw,',
         'CASE WHEN a.spec_version = ''2.35''::text AND r.points_unchecked > 0 AND r.points_unchecked < 100
                 THEN floor((r.points_raw * 200 + (100 - r.points_unchecked))::numeric / (2 * (100 - r.points_unchecked))::numeric)::bigint
                 ELSE r.points_raw END AS points_raw,
            r.points_raw AS points_earned,
            r.points_unchecked,');
  d := replace(d, 's.points_raw,', 's.points_raw, s.points_earned, s.points_unchecked,');
  d := replace(d, 'g.points_raw,', 'g.points_raw, g.points_earned, g.points_unchecked,');
  d := replace(d, 'c.points_raw,', 'c.points_raw, c.points_earned, c.points_unchecked,');
  d := replace(d, 'o.points_raw,', 'o.points_raw, o.points_earned, o.points_unchecked,');
  d := regexp_replace(d, 'area_not_confirmed\s+FROM k',
         'area_not_confirmed,
    points_earned,
    points_unchecked,
    100 - points_unchecked AS points_checked
   FROM k');
  if position('''2.35''' in d) = 0 or position('points_checked' in d) = 0 or position('item_points_v5' in d) = 0
     or position('o.points_earned' in d) = 0 then
    raise exception 'audit_summary: v2.35 changes not applied';
  end if;
  execute 'create or replace view public.audit_summary as ' || d;
end $$;

-- 3. Harness-only check and the loader ------------------------------------------------------------------------------------
alter table public.audits drop constraint if exists audits_v214_harness_only_check;
alter table public.audits add constraint audits_v214_harness_only_check check (
  spec_version <> all (array['2.14', '2.15', '2.19', '2.21', '2.25', '2.29', '2.35'])
  or (lower(btrim(vendor)) = 'ai sharc' and lower(btrim(product)) = 'harness' and audit_role = 'raw'
      and consolidated_from = '[]'::jsonb));

do $$
declare d text;
begin
  d := pg_get_functiondef('public.load_audit_bundle(jsonb)'::regprocedure);
  d := replace(d, 'if ver = ''2.29'' then', 'if ver in (''2.29'', ''2.35'') then');
  d := replace(d, '(''2.14'', ''2.15'', ''2.19'', ''2.21'', ''2.25'', ''2.29'')', '(''2.14'', ''2.15'', ''2.19'', ''2.21'', ''2.25'', ''2.29'', ''2.35'')');
  d := replace(d, 'ver in (''2.25'', ''2.29'')', 'ver in (''2.25'', ''2.29'', ''2.35'')');
  d := replace(d, 'not accepted (2.29,', 'not accepted (2.35, 2.29,');
  if position('''2.35''' in d) = 0 or position('if ver in (''2.29'', ''2.35'') then' in d) = 0 then
    raise exception 'load_audit_bundle: 2.35 not added';
  end if;
  execute d;
end $$;
