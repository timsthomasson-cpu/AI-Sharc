-- Spec v2.31 change 2 (Tim 2026-12-20): unconfirmed website candidates, never used for the audit.
alter table public.firms add column if not exists website_candidate_url text;
alter table public.firms add column if not exists website_candidate_note text;
comment on column public.firms.website_candidate_url is
  'Spec v2.31: an address the website search found but could not confirm (unreadable, or no phone or name of the firm, or another firm''s website). Never used for the audit, grade, cards or marketing.';
comment on column public.firms.website_candidate_note is 'Spec v2.31: source, date and why the candidate is not confirmed.';
-- The three candidates of the OpenAI test of 20 Dec (public.website_searches, outcome 'unconfirmed candidate').
update public.firms f set website_candidate_url = s.website_found,
       website_candidate_note = s.why || ' (OpenAI website-search test of 2026-12-20, Spec v2.31)'
  from public.website_searches s
 where s.firm_id = f.firm_id and s.outcome = 'unconfirmed candidate' and s.spec_version = '2.30-ai-test'
   and f.website_candidate_url is null;
