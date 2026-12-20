#!/usr/bin/env python3
"""Load the phones each audit saw (<prefix>__phones.json, Spec v2.32 change 4) into public.firm_phones.

Each phone is kept with its source (website, Google listing, Meta place, Yelp listing) and the dates it was
first and last seen (enrich, don't overwrite). When the firm's website could not be read and its Google and
Meta listings show different phones, the firm is flagged 'listings disagree' (firms.phone_check); neither
number then decides a match (match_agent_mention, firm lookup). A readable website, or listings that agree,
clear the flag. Only phone numbers are kept from Google (Spec s.4).
"""
import json
from pathlib import Path

SOURCES = (("website", "website"), ("google", "Google listing"), ("meta", "Meta place"), ("yelp", "Yelp listing"))


def phone_rows(rec):
    out = []
    for key, label in SOURCES:
        vals = rec.get(key)
        for p in (vals if isinstance(vals, list) else [vals]):
            if p and len(str(p)) == 10 and str(p).isdigit():
                out.append((p, label))
    return out


def phone_check(rec):
    g, m = rec.get("google"), rec.get("meta")
    if not rec.get("website_readable") and g and m and g != m:
        return "listings disagree: Google listing %s, Meta place %s (audit of %s); neither decides a match (Spec v2.32)" % (
            g, m, rec.get("checked_on"))
    return None


def load(cur, run_dir):
    n_phones = n_flags = 0
    for f in sorted(Path(run_dir).rglob("*__phones.json")):
        with open(f, encoding="utf-8") as fh:
            rec = json.load(fh)
        fid = rec.get("firm_id")
        if not fid:
            continue
        day = rec.get("checked_on")
        for phone, source in phone_rows(rec):
            cur.execute("""insert into public.firm_phones (firm_id, phone, source, first_seen, last_seen)
                           values (%s, %s, %s, coalesce(%s::date, current_date), coalesce(%s::date, current_date))
                           on conflict (firm_id, phone, source) do update set last_seen = excluded.last_seen""",
                        (fid, phone, source, day, day))
            n_phones += 1
        flag = phone_check(rec)
        cur.execute("update public.firms set phone_check = %s where firm_id = %s", (flag, fid))
        n_flags += bool(flag)
    return {"phones": n_phones, "listings_disagree": n_flags}
