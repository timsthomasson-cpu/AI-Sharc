-- Meta place sweep (Tim, 2026-12-03). The places tool exists only inside Muse, so a weekly Muse job
-- reads the Meta place listings of HVAC firms around Houston 77002 and saves them to Drive; they are
-- loaded here and the audit reads Meta places (G6.2, and the Meta rating and count for C1.1/C1.2/C1.4)
-- from this table through orchestrator/firm_registry.py. Applied to the test database 2026-12-03.

create table if not exists staging.meta_places (
  sweep_id text not null,
  place_id text not null,
  name text,
  phone text,
  phone_digits text,
  street text,
  city text,
  state text,
  zip text,
  categories text[],
  average_rating numeric,
  number_of_ratings int,
  number_of_local_ratings int,
  website text,
  website_host text,
  permanently_closed boolean,
  temporarily_closed boolean,
  first_search_term text,
  first_search_zip text,
  read_at timestamptz,
  loaded_at timestamptz not null default now(),
  primary key (sweep_id, place_id)
);
alter table staging.meta_places enable row level security;

alter table staging.meta_places add column if not exists matched_firm_id text,
  add column if not exists match_method text, add column if not exists match_candidates int;

-- Match a sweep to the firm list: Meta place ID, then phone, then website host (phone and website only
-- when exactly one firm has that value; social and directory hosts are not used).
create or replace function staging.match_meta_places(p_sweep text) returns table(method text, places int) language sql as $$
  update staging.meta_places set matched_firm_id=null, match_method=null, match_candidates=null where sweep_id=p_sweep;
  update staging.meta_places p set matched_firm_id=f.firm_id, match_method='place_id', match_candidates=1
    from public.firms f where p.sweep_id=p_sweep and f.meta_place_id=p.place_id;
  update staging.meta_places p set matched_firm_id=x.firm_id, match_method='phone', match_candidates=x.n
    from (select p2.place_id, min(f.firm_id) firm_id, count(distinct f.firm_id)::int n
          from staging.meta_places p2 join public.firms f on public.phone_digits(f.unique_primary_phone)=p2.phone_digits
          where p2.sweep_id=p_sweep and length(p2.phone_digits)>=10 group by 1) x
    where p.sweep_id=p_sweep and p.place_id=x.place_id and p.match_method is null and x.n=1;
  update staging.meta_places p set matched_firm_id=x.firm_id, match_method='website', match_candidates=x.n
    from (select p2.place_id, min(f.firm_id) firm_id, count(distinct f.firm_id)::int n
          from staging.meta_places p2 join public.firms f on public.website_host(f.website_url)=p2.website_host
          where p2.sweep_id=p_sweep and p2.website_host is not null
            and p2.website_host !~ '(facebook|instagram|yelp|google|contractors|linktr)\.' group by 1) x
    where p.sweep_id=p_sweep and p.place_id=x.place_id and p.match_method is null and x.n=1;
  select coalesce(match_method,'unmatched'), count(*)::int from staging.meta_places where sweep_id=p_sweep group by 1 order by 1;
$$;
