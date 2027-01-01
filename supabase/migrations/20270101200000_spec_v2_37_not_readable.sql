-- Spec v2.37 (Tim, 1 Jan 2027: "when re-auditing, if a firm cannot be read, do not use the old grade. mark them as
-- not readable"). A complete audit is no longer the current official audit for its firm and query when a later audit
-- of the same firm and query was unverified (the site could not be read on AI Sharc's side, s.4.1). The firm is then
-- Not readable (AI Sharc side) for that query until a later audit reads it. Audits keep the stamp '2.36'.

do $$
declare d text; old text;
begin
  d := pg_get_viewdef('public.audit_summary'::regclass, true);
  old := 'row_number() OVER (PARTITION BY c.firm_id, c.query_id, c.complete ORDER BY c.checked_at DESC, c.audit_id DESC) = 1 AS current_official';
  if position(old in d) = 0 then
    raise exception 'audit_summary: current_official expression not found';
  end if;
  d := replace(d, old,
    'row_number() OVER (PARTITION BY c.firm_id, c.query_id, c.complete ORDER BY c.checked_at DESC, c.audit_id DESC) = 1'
    || ' AND NOT (EXISTS ( SELECT 1 FROM audits nx WHERE nx.firm_id = c.firm_id AND nx.query_id = c.query_id'
    || ' AND COALESCE(nx.unverified, false) AND nx.checked_at > c.checked_at)) AS current_official');
  execute 'create or replace view public.audit_summary as ' || d;
end $$;

-- One row per firm and query whose latest audit could not read the site on AI Sharc's side, with the number of
-- unverified tries since the last audit that did read it.
create or replace view public.not_readable_firms as
select * from (
  select distinct on (a.firm_id, a.query_id)
         a.firm_id, f.name as firm, a.query_id, a.checked_at as last_tried, a.unverified_reason,
         coalesce(a.unverified, false) as latest_unverified,
         (select count(*) from audits x where x.firm_id = a.firm_id and x.query_id = a.query_id and coalesce(x.unverified, false)
            and x.checked_at > coalesce((select max(y.checked_at) from audits y where y.firm_id = a.firm_id
                                         and y.query_id = a.query_id and not coalesce(y.unverified, false)), '-infinity')) as tries
    from audits a join firms f using (firm_id)
   order by a.firm_id, a.query_id, a.checked_at desc, a.audit_id desc) z
 where latest_unverified;
