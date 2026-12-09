-- Second-network page reads (2026-12-09, Tim): firm website pages read with Playwright on Tim's
-- computer (pc/pc_reader.py) for sites the audit server could not read. The audit
-- (harness/aisharc_harness/evidence/second_network.py) uses a read of the same URL from the last
-- 14 days in place of the failed fetch, or records the second network's failure.
create table if not exists public.pc_page_reads (
  read_id      bigserial primary key,
  run_label    text not null,                 -- e.g. pc-2026-12-09
  firm_id      text references public.firms(firm_id),
  requested_url text not null,
  final_url    text,
  url_host     text not null,                 -- host without www., lower case (second_network.host_of)
  page_role    text,                          -- home | link | robots | sitemap | llms
  read_at      timestamptz not null,
  reader       text not null default 'tim-pc',
  method       text not null default 'pc-playwright',
  http_status  integer,
  error_code   text,                          -- NXDOMAIN | DEAD | CERT-INVALID | BLOCKED | null when read
  error_text   text,
  text_chars   integer,
  sha256       text,
  html         text                           -- the page as read (null on a failure)
);
create index if not exists pc_page_reads_host_idx on public.pc_page_reads (url_host, read_at desc);
create unique index if not exists pc_page_reads_run_url_idx on public.pc_page_reads (run_label, requested_url);
alter table public.pc_page_reads enable row level security;
