-- Spec v2.24 s.13 (approved by Tim 2026-12-14): places named on the firm's website, recorded by every
-- harness audit and by the area_read task. Test database only. Existing rows are untouched.

alter table public.site_extractions
  add column if not exists audit_id bigint references public.audits(audit_id) on delete set null;

comment on column public.site_extractions.audit_id is
  'Spec v2.24: the audit whose pages this place record was read from; null for the area_read task and for records before v2.24.';
comment on column public.site_extractions.sa_unnamed_wording is
  'Region wording on the website (Greater Houston, surrounding areas); from v2.24 a region alone is not a place.';

create index if not exists site_extractions_firm_latest
  on public.site_extractions (firm_id, extracted_at desc);

-- The latest place record per firm (Spec v2.24 s.13: the latest record is the one used).
create or replace view public.firm_places_latest as
select distinct on (firm_id) *
from public.site_extractions
order by firm_id, extracted_at desc, extraction_id desc;

comment on view public.firm_places_latest is
  'Spec v2.24 s.13: latest place record per firm. Distances are worked out by each report from tx_zips.';
