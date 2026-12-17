-- Spec v2.28 (approved by Tim 2026-12-17: firm emails on the firm record; released by the PR that adds this file). Test database only.
--
-- 1. delivery_checks.email_sources (where each address was found), staging.meta_places.page_email (Facebook page
--    email from the Muse Meta place lookup), firms.primary_email / primary_email_marketing_ok.
-- 2. public.firm_emails: one line per firm and address, kept across audits (Spec §4.2.1). Enrich, never overwrite.
-- 3. Notice types: 'can-spam-style' is re-read by its wording into 'address-notice' (mentions email addresses or
--    contact details) or 'privacy-only' (§4.2 item 4, v2.28).
-- 4. record_firm_email(), refresh_firm_emails() (Primary, marketing permission, firm summary), and triggers on
--    delivery_checks (each audit) and staging.meta_places (each Muse Meta place lookup).
-- 5. load_audit_bundle() also loads delivery_check.email_sources.
-- 6. View wishpond_contacts: one contact per firm with its flags (§4.2.1 Email delivery; the Wishpond interface
--    itself is built later).
-- 7. Back-fill from every existing delivery check, oldest audit first.

-- 1. Columns ----------------------------------------------------------------------------------------------------------
alter table public.delivery_checks add column if not exists email_sources jsonb;
comment on column public.delivery_checks.email_sources is
  'Spec v2.28 §4.2.1: [{email, source_type, source_url}] — where each address in emails_found was found.';
alter table staging.meta_places add column if not exists page_email text;
comment on column staging.meta_places.page_email is
  'Spec v2.28 §13: the email shown on the place''s Facebook page, exactly as shown, from the Muse Meta place lookup; null when none is shown.';
alter table public.firms add column if not exists primary_email text;
alter table public.firms add column if not exists primary_email_marketing_ok boolean;
comment on column public.firms.primary_email is 'Spec v2.28 §4.2.1: the Primary email from firm_emails (kept up to date by refresh_firm_emails).';
comment on column public.firms.primary_email_marketing_ok is 'Spec v2.28 §4.2.1: the marketing permission of the Primary email.';

-- 2. Firm emails ------------------------------------------------------------------------------------------------------
create table if not exists public.firm_emails (
  firm_id          text not null references public.firms (firm_id) on update cascade,
  email            text not null,
  source_type      text not null,
  source_url       text,
  first_seen       date not null,
  last_seen        date not null,
  is_primary       boolean not null default false,
  do_not_harvest   text not null default 'none',
  notice_wording   text,
  notice_page      text,
  notice_date      date,
  still_published  boolean not null default true,
  opted_out        boolean not null default false,
  opted_out_date   date,
  opted_out_source text,
  marketing_ok     boolean not null default false,
  marketing_reason text,
  last_audit_id    bigint,
  updated_at       timestamptz not null default now(),
  primary key (firm_id, email),
  constraint firm_emails_source_type_check check (source_type in (
    'website contact page', 'website footer', 'website other page', 'website click-to-email link',
    'website structured data', 'Facebook page (Muse)', 'website (page not recorded)')),
  constraint firm_emails_do_not_harvest_check check (do_not_harvest in (
    'none', 'privacy-only', 'address-notice', 'prohibiting', 'not-checkable')),
  constraint firm_emails_email_check check (email = lower(email) and email like '%_@_%._%')
);
alter table public.firm_emails enable row level security;
comment on table public.firm_emails is
  'Spec v2.28 §4.2.1: each firm''s emails across audits, with source, do-not-harvest result, opt-out and the rule-set '
  'marketing permission. Delivery only, never scored. Enrich, never overwrite; an opt-out is never undone by an audit.';

-- 3. Notice types -----------------------------------------------------------------------------------------------------
create or replace function public.notice_type_v228(p_type text, p_wording text)
returns text language sql immutable set search_path = public, pg_temp as $$
  select case
    when p_type = 'can-spam-style' and coalesce(p_wording, '') ~* '(e-?mail|contact (details|information))' then 'address-notice'
    when p_type = 'can-spam-style' then 'privacy-only'
    when p_type in ('none', 'privacy-only', 'address-notice', 'prohibiting') then p_type
    else 'none' end
$$;

update public.delivery_checks set notice_type = public.notice_type_v228(notice_type, notice_wording)
where notice_type = 'can-spam-style';

-- 4. Functions and triggers -------------------------------------------------------------------------------------------
create or replace function public.record_firm_email(p_firm text, p_email text, p_source_type text, p_source_url text,
                                                    p_seen date, p_notice text, p_wording text, p_page text,
                                                    p_audit bigint)
returns void language plpgsql set search_path = public, pg_temp as $$
declare e text := lower(trim(p_email));
begin
  if p_firm is null or e is null or e !~ '^[^@\s]+@[^@\s]+\.[a-z]{2,}$' then return; end if;
  insert into public.firm_emails as fe (firm_id, email, source_type, source_url, first_seen, last_seen,
                                        do_not_harvest, notice_wording, notice_page, notice_date, last_audit_id)
  values (p_firm, e, p_source_type, nullif(p_source_url, ''), p_seen, p_seen,
          coalesce(p_notice, 'none'), nullif(p_wording, ''), nullif(p_page, ''), p_seen, p_audit)
  on conflict (firm_id, email) do update
    set last_seen       = greatest(fe.last_seen, excluded.last_seen),
        still_published = case when excluded.last_seen >= fe.last_seen then true else fe.still_published end,
        -- the site's notice is its current state: take the newer read; source and first_seen never change
        do_not_harvest  = case when excluded.last_seen >= fe.last_seen and fe.source_type <> 'Facebook page (Muse)'
                               then excluded.do_not_harvest else fe.do_not_harvest end,
        notice_wording  = case when excluded.last_seen >= fe.last_seen and fe.source_type <> 'Facebook page (Muse)'
                               then excluded.notice_wording else fe.notice_wording end,
        notice_page     = case when excluded.last_seen >= fe.last_seen and fe.source_type <> 'Facebook page (Muse)'
                               then excluded.notice_page else fe.notice_page end,
        notice_date     = case when excluded.last_seen >= fe.last_seen then excluded.notice_date else fe.notice_date end,
        last_audit_id   = coalesce(excluded.last_audit_id, fe.last_audit_id),
        updated_at      = now();
end $$;

create or replace function public.refresh_firm_emails(p_firm text)
returns void language plpgsql set search_path = public, pg_temp as $$
declare
  v_primary text;
  v_site_notice text;
begin
  -- The website's current notice: from the firm's latest delivery check on a readable website.
  select public.notice_type_v228(d.notice_type, d.notice_wording) into v_site_notice
  from public.delivery_checks d join public.audits a using (audit_id)
  where a.firm_id = p_firm and not coalesce(a.no_readable_website, false)
  order by a.checked_at desc limit 1;

  -- Primary (§4.2): the latest single Primary still published; else, with no website email still published,
  -- the newest Facebook page email.
  select fe.email into v_primary
  from public.delivery_checks d join public.audits a using (audit_id)
       join public.firm_emails fe on fe.firm_id = a.firm_id and fe.email = lower(d.primary_email)
  where a.firm_id = p_firm and fe.still_published and d.primary_email not in ('', 'None', 'Multiple')
  order by a.checked_at desc limit 1;
  if v_primary is null and not exists (select 1 from public.firm_emails
                                       where firm_id = p_firm and still_published
                                         and source_type <> 'Facebook page (Muse)') then
    select email into v_primary from public.firm_emails
    where firm_id = p_firm and still_published and source_type = 'Facebook page (Muse)'
    order by last_seen desc, email limit 1;
  end if;

  update public.firm_emails fe
     set is_primary = coalesce(fe.email = v_primary, false),
         marketing_reason = case
           when not fe.still_published then 'no longer published'
           when fe.opted_out then 'opted out'
           when fe.source_type <> 'Facebook page (Muse)' and fe.do_not_harvest = 'address-notice'
             then 'address notice on the website'
           when fe.source_type <> 'Facebook page (Muse)' and fe.do_not_harvest = 'prohibiting'
             then 'prohibiting term on the website'
           when fe.source_type = 'Facebook page (Muse)' and v_site_notice in ('address-notice', 'prohibiting')
             then 'the firm''s website bars it (' || v_site_notice || ')'
           else 'ok' end,
         updated_at = now()
   where fe.firm_id = p_firm;
  update public.firm_emails set marketing_ok = (marketing_reason = 'ok') where firm_id = p_firm;

  update public.firms f
     set primary_email = v_primary,
         primary_email_marketing_ok = (select marketing_ok from public.firm_emails
                                       where firm_id = p_firm and email = v_primary)
   where f.firm_id = p_firm;
end $$;

create or replace function public.process_delivery_check(p_audit bigint)
returns void language plpgsql set search_path = public, pg_temp as $$
declare
  d public.delivery_checks;
  a public.audits;
  v_notice text;
  v_seen date;
  s jsonb;
  v_emails text[] := '{}';
begin
  select * into d from public.delivery_checks where audit_id = p_audit;
  select * into a from public.audits where audit_id = p_audit;
  if d.audit_id is null or a.audit_id is null
     or not exists (select 1 from public.firms where firm_id = a.firm_id) then return; end if;
  v_notice := public.notice_type_v228(d.notice_type, d.notice_wording);
  v_seen := coalesce(d.date_checked, a.checked_at::date);

  if jsonb_typeof(d.email_sources) = 'array' then
    for s in select * from jsonb_array_elements(d.email_sources) loop
      perform public.record_firm_email(a.firm_id, s ->> 'email', s ->> 'source_type', s ->> 'source_url', v_seen,
                                       v_notice, d.notice_wording, d.notice_wording_page, p_audit);
      v_emails := v_emails || lower(s ->> 'email');
    end loop;
  elsif jsonb_typeof(d.emails_found) = 'array' then
    -- audits before v2.28 recorded no source per address
    for s in select * from jsonb_array_elements(d.emails_found) loop
      perform public.record_firm_email(a.firm_id, s #>> '{}', 'website (page not recorded)',
        case when lower(s #>> '{}') = lower(d.primary_email) then d.primary_email_source end,
        v_seen, v_notice, d.notice_wording, d.notice_wording_page, p_audit);
      v_emails := v_emails || lower(s #>> '{}');
    end loop;
  end if;

  -- A readable website that no longer shows a website address: still_published becomes No (the line stays).
  if not coalesce(a.no_readable_website, false) then
    update public.firm_emails
       set still_published = false, updated_at = now()
     where firm_id = a.firm_id and source_type <> 'Facebook page (Muse)'
       and last_seen < v_seen and not (email = any (v_emails));
  end if;

  perform public.refresh_firm_emails(a.firm_id);
end $$;

create or replace function public.trg_delivery_check_firm_emails()
returns trigger language plpgsql set search_path = public, pg_temp as $$
begin
  new.notice_type := public.notice_type_v228(new.notice_type, new.notice_wording);
  return new;
end $$;

create or replace function public.trg_delivery_check_firm_emails_after()
returns trigger language plpgsql set search_path = public, pg_temp as $$
begin
  -- a fault here must never stop an audit loading (firm emails are delivery only)
  begin
    perform public.process_delivery_check(new.audit_id);
  exception when others then
    raise warning 'firm_emails not updated for audit %: %', new.audit_id, sqlerrm;
  end;
  return null;
end $$;

drop trigger if exists delivery_check_notice_type on public.delivery_checks;
create trigger delivery_check_notice_type before insert or update of notice_type, notice_wording
  on public.delivery_checks for each row execute function public.trg_delivery_check_firm_emails();
drop trigger if exists delivery_check_firm_emails on public.delivery_checks;
create trigger delivery_check_firm_emails after insert
  on public.delivery_checks for each row execute function public.trg_delivery_check_firm_emails_after();

create or replace function public.trg_meta_place_firm_email()
returns trigger language plpgsql set search_path = public, pg_temp as $$
begin
  if new.matched_firm_id is not null and nullif(trim(new.page_email), '') is not null then
    perform public.record_firm_email(new.matched_firm_id, new.page_email, 'Facebook page (Muse)', null,
                                     coalesce(new.read_at::date, current_date), 'not-checkable', null, null, null);
    perform public.refresh_firm_emails(new.matched_firm_id);
  end if;
  return null;
end $$;

drop trigger if exists meta_place_firm_email on staging.meta_places;
create trigger meta_place_firm_email after insert or update of page_email, matched_firm_id
  on staging.meta_places for each row execute function public.trg_meta_place_firm_email();

-- 6. Wishpond contacts ------------------------------------------------------------------------------------------------
create or replace view public.wishpond_contacts with (security_invoker = true) as
select f.firm_id, f.name as firm_name, fe.email, fe.source_type, fe.do_not_harvest, fe.marketing_ok,
       fe.marketing_reason, fe.opted_out, fe.last_seen
from public.firms f join public.firm_emails fe on fe.firm_id = f.firm_id and fe.is_primary;
comment on view public.wishpond_contacts is
  'Spec v2.28 §4.2.1 Email delivery: one contact per firm (its Primary email) with its flags; only marketing_ok rows '
  'go on a send list. Postal address for every advertising email: PO Box 1622, Coppell, TX 75019.';

revoke all on function public.record_firm_email(text, text, text, text, date, text, text, text, bigint) from public, anon, authenticated;
revoke all on function public.refresh_firm_emails(text) from public, anon, authenticated;
revoke all on function public.process_delivery_check(bigint) from public, anon, authenticated;
revoke all on public.wishpond_contacts from anon, authenticated;

-- 5. Loader -----------------------------------------------------------------------------------------------------------
create or replace function public.load_audit_bundle(bundle jsonb)
returns jsonb
language plpgsql
set search_path = public, pg_temp
as $fn$
declare
  x         jsonb;
  a         jsonb;
  new_id    bigint;
  fname     text;
  ts        text;
  ver       text;
  n_rows    int;
  n_cat     int;
  n_item    int;
  n_sugg    int;
  want      int[];
  nrw       boolean;
  reason    text;
  loaded    jsonb := '[]'::jsonb;
  skipped   jsonb := '[]'::jsonb;
  rejected  jsonb := '[]'::jsonb;
begin
  for x in select * from jsonb_array_elements(bundle -> 'audits') loop
    fname := x ->> 'file';
    a     := x -> 'audit';
    if exists (select 1 from audits where file_hash = x ->> 'file_hash') then
      skipped := skipped || jsonb_build_object('file', fname, 'reason', 'already loaded (same file hash)');
      continue;
    end if;
    begin
      ts := a ->> 'checked_at';
      if ts !~ '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$' then
        raise exception 'checked_at % is not ISO 8601 with seconds and offset', ts;
      end if;
      if split_part(fname, '__', 4) <> replace(substr(ts,1,10),'-','') || 'T' || replace(substr(ts,12,8),':','') || replace(substr(ts,20),':','') then
        raise exception 'checked_at % does not match filename timestamp %', ts, split_part(fname, '__', 4);
      end if;

      -- Row counts by spec_version (Spec v2.25 §13).
      ver := a ->> 'spec_version';
      if ver = '2.25' then
        want := array[57, 7, 32, 18];
      elsif ver = '2.21' then
        want := array[51, 7, 26, 18];
      elsif ver = '2.19' then
        want := array[50, 7, 26, 17];
      elsif ver = '2.15' then
        want := array[51, 7, 27, 17];
      elsif ver = '2.14' then
        want := array[48, 7, 27, 14];
      elsif ver in ('2.1', '2.2', '2.3', '2.4', '2.5', '2.6') then
        want := array[36, 7, 21, 8];   -- historical test data, accepted as before
      else
        raise exception 'spec_version % not accepted (2.25, 2.21, 2.19, 2.15 or 2.14, or historical 2.1-2.6)', ver;
      end if;
      n_rows := jsonb_array_length(x -> 'rows');
      select count(*) filter (where r ->> 'row_type' = 'Category result'),
             count(*) filter (where r ->> 'row_type' = 'Item'),
             count(*) filter (where r ->> 'row_type' = 'Ranking Suggestion')
        into n_cat, n_item, n_sugg
        from jsonb_array_elements(x -> 'rows') r;
      -- Spec v2.14 §13 (Tim 2026-11-28): agent audits are retired; a 2.14 audit is the harness audit. Historical
      -- audits keep whatever vendor/product they carry.
      if ver in ('2.14', '2.15', '2.19', '2.21', '2.25') and (lower(btrim(coalesce(a ->> 'vendor', ''))) <> 'ai sharc'
                           or lower(btrim(coalesce(a ->> 'product', ''))) <> 'harness') then
        raise exception 'vendor/product %/% not accepted for spec_version %: agent audits are retired (Spec v2.14 §13); a % audit is the harness audit (AI Sharc / harness)',
          a ->> 'vendor', a ->> 'product', ver, ver;
      end if;
      if n_rows <> want[1] or n_cat <> want[2] or n_item <> want[3] or n_sugg <> want[4] then
        raise exception 'row counts % (%/%/%) do not reconcile to % (%/%/%) for spec_version %',
          n_rows, n_cat, n_item, n_sugg, want[1], want[2], want[3], want[4], ver;
      end if;

      -- v2.14 / v2.15 run-block fields; false / null on historical files.
      if ver in ('2.14', '2.15', '2.19', '2.21', '2.25') then
        if jsonb_typeof(a -> 'no_readable_website') <> 'boolean' or jsonb_typeof(a -> 'identity_not_confirmed') <> 'boolean' then
          raise exception 'no_readable_website and identity_not_confirmed must be booleans on a % audit', ver;
        end if;
        nrw := (a ->> 'no_readable_website')::boolean;
        reason := nullif(a ->> 'access_reason', '');
      else
        nrw := false;
        reason := null;
      end if;

      -- The harness audits firms from the central firm list, so the firm normally exists already. A firm it does
      -- not know is added with its verification status, where it came from and its service type. An existing firm
      -- is never changed here (enrich, don't overwrite).
      insert into firms (firm_id, name, primary_business_category, website_url, trade, meta_place_id,
                         verification_status, discovery_source, service_type)
      select x #>> '{firm,firm_id}', x #>> '{firm,name}', x #>> '{firm,primary_business_category}',
             x #>> '{firm,website_url}', x #>> '{firm,trade}', x #>> '{firm,meta_place_id}',
             case when coalesce(x #>> '{firm,website_url}', x #>> '{firm,meta_place_id}') is not null
                  then 'verified' else 'unverified' end,
             'harness audit ' || coalesce(a ->> 'run_id', ''),
             coalesce(nullif(x #>> '{firm,service_type}', ''), 'not_set')
      on conflict (firm_id) do nothing;

      insert into audits (firm_id, run_id, query, town_zip, query_id, checked_at, checked_at_text, spec_version, vendor, product,
                          evidence_source, file_hash, primary_email, primary_email_source, website_home, service_page, harness,
                          website_unreadable, unverified, unverified_reason, f_reason,
                          no_readable_website, access_reason, identity_not_confirmed,
                          strong_listing, strong_listing_platform)
      values (x #>> '{firm,firm_id}', a ->> 'run_id', a ->> 'query', a ->> 'town_zip', a ->> 'query_id', ts::timestamptz, ts,
              ver, a ->> 'vendor', a ->> 'product', a ->> 'evidence_source', x ->> 'file_hash',
              nullif(nullif(a ->> 'primary_email', 'None'), ''), nullif(a ->> 'primary_email_source', ''),
              a ->> 'website_home', a ->> 'service_page', a ->> 'harness',
              coalesce((a ->> 'website_unreadable')::boolean, false), coalesce((a ->> 'unverified')::boolean, false),
              nullif(a ->> 'unverified_reason', ''), nullif(a ->> 'f_reason', ''),
              nrw, reason, case when ver in ('2.14', '2.15', '2.19', '2.21', '2.25') then (a ->> 'identity_not_confirmed')::boolean else false end,
              -- Spec v2.25 §5: the strong-listing yes/no and platform only (never the rating or review figures).
              case when ver = '2.25' then coalesce((a ->> 'strong_listing')::boolean, false) else false end,
              case when ver = '2.25' and coalesce((a ->> 'strong_listing')::boolean, false)
                   then nullif(a ->> 'strong_listing_platform', '') end)
      returning audit_id into new_id;

      insert into audit_rows (audit_id, seq_no, stage, row_type, category_or_gate, item, result, source_url, evidence_note,
                              why_it_matters, website_change, listing_change, operational_change, fix_priority, counts_toward, populates,
                              gap_side, gap_reason)
      select new_id, (r ->> 'seq_no')::int, r ->> 'stage', r ->> 'row_type', r ->> 'category_or_gate', r ->> 'item', r ->> 'result',
             r ->> 'source_url', r ->> 'evidence_note', r ->> 'why_it_matters', r ->> 'website_change', r ->> 'listing_change',
             r ->> 'operational_change', r ->> 'fix_priority', r ->> 'counts_toward', r ->> 'populates',
             nullif(r ->> 'gap_side', ''), nullif(r ->> 'gap_reason', '')
      from jsonb_array_elements(x -> 'rows') r;

      if jsonb_typeof(x -> 'delivery_check') = 'object' then
        insert into delivery_checks (audit_id, date_checked, published_business_email, emails_found, primary_email, primary_email_source,
                                     primary_email_rule, collection_method, do_not_harvest_notice_present, notice_wording,
                                     notice_wording_page, notice_type, can_spam_requirements_met, can_spam_note, delivery_route,
                                     delivery_route_reason, note, email_sources)
        select new_id, (d ->> 'date_checked')::date, d ->> 'published_business_email',
               case jsonb_typeof(d -> 'emails_found') when 'array' then d -> 'emails_found'
                                                       when 'string' then (d ->> 'emails_found')::jsonb
                                                       else '[]'::jsonb end,
               d ->> 'primary_email', nullif(d ->> 'primary_email_source', ''), d ->> 'primary_email_rule', d ->> 'collection_method',
               d ->> 'do_not_harvest_notice_present', d ->> 'notice_wording', d ->> 'notice_wording_page', d ->> 'notice_type',
               d ->> 'can_spam_requirements_met', d ->> 'can_spam_note', d ->> 'delivery_route', d ->> 'delivery_route_reason', d ->> 'note',
               case jsonb_typeof(d -> 'email_sources') when 'array' then d -> 'email_sources' else null end
        from (select x -> 'delivery_check' as d) q;
      end if;

      loaded := loaded || jsonb_build_object('file', fname, 'audit_id', new_id);
    exception when others then
      rejected := rejected || jsonb_build_object('file', fname, 'reason', sqlerrm);
    end;
  end loop;
  return jsonb_build_object('loaded', jsonb_array_length(loaded), 'skipped', skipped, 'rejected', rejected, 'audits', loaded);
end;
$fn$;

revoke all on function public.load_audit_bundle(jsonb) from public, anon, authenticated;
grant execute on function public.load_audit_bundle(jsonb) to service_role;

-- 7. Back-fill, oldest audit first ------------------------------------------------------------------------------------
do $$
declare r record;
begin
  for r in select d.audit_id from public.delivery_checks d join public.audits a using (audit_id)
           order by a.checked_at, d.audit_id loop
    perform public.process_delivery_check(r.audit_id);
  end loop;
end $$;
