-- Spec v2.36 amendment 5a (Tim 2026-12-31): every licence the register build reads, and where it went,
-- so a licence added to a firm that already holds another licence is not looked up again.
create table if not exists public.register_licences (
  licence_number text not null,
  licence_type   text not null,
  firm_id        text references public.firms(firm_id) on delete set null,
  outcome        text not null,
  checked_on     date not null default current_date,
  primary key (licence_number, licence_type)
);
alter table public.register_licences enable row level security;
-- Back-fill from the first Plano build (31 Dec): the licences already on a firm record it created.
insert into public.register_licences (licence_number, licence_type, firm_id, outcome, checked_on)
select licence_number, coalesce(licence_type, 'A/C Contractor'), firm_id,
       case when firm_status = 'register only' then 'register only' else 'accepted new' end, first_seen_date
  from public.firms
 where discovery_source like 'TDLR register%' and licence_number is not null
on conflict do nothing;
