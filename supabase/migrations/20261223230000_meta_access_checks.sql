-- Where each Meta Model API run connects from and which models Meta lists for it (Tim, 23 Dec 2026: "let's save the
-- ip address and country and see if we can detect a pattern"). Written by orchestrator/meta_access.py. Test database.
-- Only our own server's address is stored; no key and no firm or customer data.
create table if not exists staging.meta_access_checks (
  id            bigint generated always as identity primary key,
  checked_at    timestamptz not null default now(),
  purpose       text not null,               -- shopping queries | follow-up questions | check only
  ip            text,                        -- server's public address and place, ipinfo.io
  country       text,
  region        text,
  city          text,
  network       text,
  ip_2          text,                        -- second opinion, cloudflare.com
  country_2     text,
  api_base      text not null,
  api_ip        text,                        -- the Meta server reached (shows IPv4 or IPv6)
  models        text[],                      -- null when the list could not be read, {} when Meta lists none
  error         text,
  server_region text,
  deployment_id text
);
alter table staging.meta_access_checks enable row level security;
comment on table staging.meta_access_checks is
  'One row per Meta Model API run: the server''s public address and country, and the models Meta listed for the key.';
