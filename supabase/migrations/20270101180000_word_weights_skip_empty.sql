-- Refresh the firm-name word weights only when an insert or delete statement changed at least one row.
-- load_audit_bundle inserts each audited firm with "on conflict (firm_id) do nothing", so a batch of 170
-- audits ran the full refresh (~0.5 s over 13,500 firms) 170 times and hit the 120 s statement timeout (1 Jan 2027).
create or replace function public.firms_word_weights_changed_trg() returns trigger
language plpgsql set search_path to 'public', 'pg_temp' as $$
begin
  if exists (select 1 from changed_rows) then
    perform public.refresh_firm_name_word_weights();
  end if;
  return null;
end; $$;

drop trigger if exists firms_word_weights_ins on public.firms;
create trigger firms_word_weights_ins after insert on public.firms
  referencing new table as changed_rows for each statement execute function public.firms_word_weights_changed_trg();

drop trigger if exists firms_word_weights_del on public.firms;
create trigger firms_word_weights_del after delete on public.firms
  referencing old table as changed_rows for each statement execute function public.firms_word_weights_changed_trg();
