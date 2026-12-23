#!/usr/bin/env python3
"""Website search with Brave, and directory listings taken off the firm list (RUN_TASK=website_search,
Spec v2.30 changes 1-3, asked for by Tim 2026-12-19).

Which firms: RUN_FIRM_IDS (comma separated), or every firm named in a pilot query's runs (QUERY_LIKE,
default 'hvac-houston-77002-%') that needs it:
  - no website on record, or a website on a directory or shared host (change 2), or
  - its latest audit recorded the website PARKED, WRONG-CONTENT, DEAD or SUSPENDED (firm side).
Closed firms are skipped. CERT-INVALID, BLOCKED and NO-RESPONSE sites are the firm's own and are not searched.
A firm already marked 'directory listing' is searched again (a website found later makes it a firm again).

Per firm, up to three Brave searches (stop at the first accepted website):
  1. "<name>" <town> TX      2. "(xxx) xxx-xxxx" (main phone)
  3. a second phone, else "<name>" <town> TX website
Candidates: result hosts that are not directory, social, search or builder hosts; at most five domains.
Each candidate's home page is read with the website reader (two methods) and accepted when it is readable,
not parked or a placeholder, and (a) shows one of the firm's phones (text, tel: link or structured data), or
(b) its website name equals the firm's normalised name and the page names the firm's town or a ZIP in
its area (firm_area.py). A domain held by another firm: same normalised name -> merged; different name -> reported, not written.

Writes (unless DRY_RUN=1): firms.website_url (the old address kept in notes when it was parked, wrong
content, dead, suspended or a directory page), public.website_searches (one row per firm and search), and
firm_status 'directory listing' for records that are not firms (change 3) -- or back to NULL (in business)
when a record so marked now has a website or Google place.
"""
import json
import os
import re
import sys
import time
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "harness"))

import firm_area as FA  # noqa: E402
from aisharc_harness.evidence import search as S  # noqa: E402
from aisharc_harness.rules import directories as D  # noqa: E402
from aisharc_harness.rules.engine import norm_phone, norm_text  # noqa: E402

REPLACEABLE = ("PARKED", "WRONG-CONTENT", "DEAD", "SUSPENDED")
MAX_DOMAINS = 5
# Phones written with spaces around the separators, e.g. "(713) 249 - 6132" (ThermoTex, 19 Dec run).
LOOSE_PHONE = re.compile(r"(?<!\d)(?:\+?1[\s.-]*)?\(?\d{3}\)?\s*[-.\s]?\s*\d{3}\s*[-.\s]\s*\d{4}(?!\d)")
DIRECTORY_STATUS = "directory listing"
TODAY = date.today().isoformat()


def phone_text(p):
    n = norm_phone(p)
    return "(%s) %s-%s" % (n[:3], n[3:6], n[6:]) if n else None


def queries_for(firm):
    town = firm.get("town") or "Houston"
    qs = ['"%s" %s TX' % (firm["name"].strip(), town)]
    phones = [phone_text(p) for p in firm["phones"]]
    phones = [p for p in dict.fromkeys(phones) if p]
    if phones:
        qs.append('"%s"' % phones[0])
    qs.append('"%s"' % phones[1] if len(phones) > 1 else '"%s" %s TX website' % (firm["name"].strip(), town))
    return qs


def candidates(results, seen):
    """Result URLs that may be a firm's own site, as home-page URLs, one per registrable domain; and
    the directory pages among the results."""
    out, dirs = [], []
    for r in results:
        url = r.get("url") or ""
        host = D.host_of(url)
        if not host:
            continue
        if D.is_directory_url(url):
            dirs.append(r)
            continue
        dom = ".".join(host.split(".")[-2:])
        if dom in seen:
            continue
        seen.add(dom)
        scheme = "https" if url.lower().startswith("https") else "http"
        out.append("%s://%s/" % (scheme, host))
    return out, dirs


def judge(firm, page, lead_phones=frozenset()):
    """page: {"url", "final_url", "html", "text", "readable", "parked", "site_name", "phones"}.
    Returns (accepted, method, why)."""
    if not page.get("readable"):
        return False, None, "not readable"
    if page.get("parked"):
        return False, None, "parked or placeholder"
    if D.is_directory_url(page.get("final_url")):
        return False, None, "redirects to a directory page"
    # A phone also held by a firm with a different name is a lead or call-centre number (s.13): it does not
    # show that a page is this firm's website (19 Dec run: a carpet-cleaning lead page showed AC Repair TX's number).
    own = ({norm_phone(p) for p in firm["phones"]} - {None}) - set(lead_phones)
    seen = {norm_phone(p) for p in page.get("phones") or []} - {None}
    town = firm.get("town") or "Houston"
    if own & seen:
        # Spec v2.33 amendment (Tim 2026-12-21): a phone match alone is not enough; the page must also show the
        # firm's name (21 Dec: a medical billing site, Careman Air Systems and Master HVAC Solutions showed the
        # phone of firms with other names).
        if name_on_page(firm["name"], page.get("site_name"), page.get("text"), town):
            return True, "phone and name", "shows %s and the firm's name" % phone_text(sorted(own & seen)[0])
        return False, None, "shows %s but not the firm's name (site name %r)" % (
            phone_text(sorted(own & seen)[0]), page.get("site_name") or "")
    name_ok = names_match(page.get("site_name"), firm["name"], town)
    text = page.get("text") or ""
    area_ok = FA.of(firm).in_text(text) or bool(re.search(r"\b%s\b" % re.escape(town), text, re.I))
    if name_ok and area_ok:
        return True, "name and area", "website name %r and %s named; phone not shown" % (page["site_name"], town)
    if name_ok:
        return False, None, "name matches but the page names neither %s nor a ZIP in its area" % town
    return False, None, "neither a phone of the firm nor its name (site name %r)" % (page.get("site_name") or "")


NAME_STOP = D.AREA_WORDS | {
    "ac", "a", "c", "air", "conditioning", "conditioner", "heating", "heat", "cooling", "cool", "hvac", "and",
    "repair", "repairs", "service", "services", "plumbing", "electric", "electrical", "mechanical", "company", "co",
    "inc", "llc", "corp", "ltd", "systems", "system", "the", "of", "pro", "pros", "expert", "experts", "home",
    "installation", "installations", "refrigeration", "duct", "contractor", "contractors", "solutions", "comfort",
    "climate", "group", "tx", "texas", "near", "me", "residential", "commercial"}


def name_on_page(firm_name, site_name, text, town="Houston"):
    """Spec v2.33 amendment (21 Dec): does the page show the firm's name? Yes when the website's name matches
    (names_match), when every distinctive word of the firm's name (3+ letters, not a trade, legal or place word)
    is on the page, or, for a name with no distinctive word, when the whole name is on the page. Spaces are
    ignored ('3 Echo 1' = '3echo1')."""
    if names_match(site_name, firm_name, town):
        return True
    page = norm_text(" ".join([site_name or "", (text or "")[:20000]]))
    flat = page.replace(" ", "")
    words = [w for w in norm_text(firm_name).split() if w not in NAME_STOP and w not in norm_text(town or "").split()]
    key = [w for w in words if len(w) >= 3]
    if key:
        return all(re.search(r"\b%s\b" % re.escape(w), page) or w in flat for w in key)
    whole = norm_text(firm_name).replace(" ", "")
    return bool(whole) and whole in flat


def names_match(site_name, firm_name, town="Houston"):
    """Spec v2.31 change 4 (s.6.6, website search only): the normalised names are equal once the spaces
    between words are ignored ('Cold Harbour' = 'Coldharbour') and a trailing town (the firm's town or Houston,
    optionally followed by TX) is dropped from the website's name."""
    if not site_name or not firm_name:
        return False
    a, b = norm_text(site_name), norm_text(firm_name)
    if a == b:
        return True
    towns = {norm_text(town or ""), "houston"} - {""}
    for t in sorted(towns, key=len, reverse=True):
        a = re.sub(r"\s+%s(?:\s+(?:tx|texas))?$" % re.escape(t), "", a)
    return a.replace(" ", "") == b.replace(" ", "")


def contact_link(html, base):
    """The first link on the page whose address or text says 'contact', on the same host, as an absolute URL."""
    import urllib.parse
    host = D.host_of(base)
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', html or "", re.I | re.S):
        href, label = m.group(1), re.sub(r"<[^>]+>", " ", m.group(2))
        if "contact" not in href.lower() and "contact" not in label.lower():
            continue
        url = urllib.parse.urljoin(base, href)
        if url.lower().startswith("http") and D.host_of(url) == host:
            return url
    return None


def read_page(url, firm_name):
    """Read a candidate home page with the audit's website reader."""
    import run_audit as RA
    from aisharc_harness.evidence import fetchers as F
    fw = F.fetch_website(url)
    initial, rendered = fw.get("initial_html"), fw.get("rendered")
    html = ""
    final = url
    if initial is not None and initial.accessible and initial.exact:
        html, final = initial.exact, initial.source_url or url
    elif rendered is not None and rendered.accessible and rendered.exact:
        html, final = rendered.exact, rendered.source_url or url
    text = fw.get("text") or ""
    readable = bool(text)
    page = {"url": url, "final_url": final, "html": html, "text": text, "readable": readable}
    if not readable:
        return page
    phones = list(RA.find_phones(text)) + list(RA.tel_link_phones(html)) + LOOSE_PHONE.findall(text)
    try:
        ld = F.parse_json_ld(html) or {}
        tel = (ld.get("node") or {}).get("telephone")
        if tel:
            phones += tel if isinstance(tel, list) else [tel]
    except Exception:  # noqa: BLE001 — structured data is a bonus, not a requirement
        pass
    # The phone and town are often only on the contact page (ThermoTex, 19 Dec run): read it too, same host only.
    contact = contact_link(html, final)
    if contact:
        try:
            ev = F.fetch_url(contact)
            if ev.accessible and ev.exact:
                ctext = F.html_to_text(ev.exact)
                text = text + "\n" + ctext
                page["text"] = text
                page["contact_url"] = contact
                phones += list(RA.find_phones(ctext)) + list(RA.tel_link_phones(ev.exact)) + LOOSE_PHONE.findall(ctext)
        except Exception:  # noqa: BLE001 — the contact page is a bonus
            pass
    page["phones"] = [str(p) for p in phones]
    page["parked"] = RA.is_parked_page(text, final) or bool(
        RA.placeholder_or_empty({"home_text": text, "home_html": html}, {"name": firm_name}))
    try:
        name, how = RA.site_name_from_html(html, final, firm_name)
        # The name must be the site's own (structured data, og:site_name, logo, title), not the firm's name
        # merely appearing in the text: a page about another business can mention it.
        page["site_name"] = None if (how or "").startswith("firm name found in visible text") else name
    except Exception:  # noqa: BLE001
        page["site_name"] = None
    return page


def search_firm(firm, search=S.search_top, read=read_page, pause=1.0, lead_phones=frozenset()):
    """Run the searches for one firm. Returns a result dict (no database access)."""
    seen, tried, dirs, done = set(), [], [], []
    for q in queries_for(firm):
        results = search(q)
        done.append({"q": q, "results": len(results)})
        cands, d = candidates(results, seen)
        fid_words = set(D.name_words(firm["name"]))
        own = {norm_phone(p) for p in firm["phones"]} - {None}
        for r in d:
            blob = "%s %s" % (r.get("title", ""), r.get("excerpt", ""))
            if (own & {norm_phone(p) for p in re.findall(r"\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}", blob)}) or \
                    (fid_words and fid_words <= set(D.name_words(blob))):
                if r["url"] not in [x["url"] for x in dirs]:
                    dirs.append({"url": r["url"], "title": r.get("title", "")[:120]})
        for url in cands:
            if len(tried) >= MAX_DOMAINS:
                break
            try:
                page = read(url, firm["name"])
            except Exception as exc:  # noqa: BLE001 — one bad page never stops the run
                page = {"url": url, "final_url": url, "readable": False, "error": str(exc)[:200]}
            ok, method, why = judge(firm, page, lead_phones)
            tried.append({"url": url, "final_url": page.get("final_url"), "accepted": ok, "why": why})
            if ok:
                return {"outcome": "website found", "website": page.get("final_url") or url, "method": method,
                        "why": why, "queries": done, "tried": tried, "directory_listings": dirs}
        if pause:
            time.sleep(pause)
    return {"outcome": "no own website found", "website": None, "method": None, "why": None,
            "queries": done, "tried": tried, "directory_listings": dirs}


def google_step(firm, key, lead_phones=frozenset()):
    """Spec v2.33 (Tim 2026-12-20: "make the google listing website the first step in the website search"): find the
    firm's Google listing (by name and town, then by phone; the listing's phone is one of the firm's, or its name
    matches and its address is in the firm's area) and judge the listing's Website by rule (a) or (b)."""
    import website_search_google as G
    from aisharc_harness.evidence import google_places as GP
    try:
        return G.search_firm_google(firm, key, GP.text_search, lead_phones=lead_phones)
    except Exception as exc:  # noqa: BLE001 — Brave and OpenAI still run
        return {"outcome": "error", "why": str(exc)[:300], "queries": []}


def google_candidate(gres):
    """An unconfirmed candidate from the Google listing's Website (Spec v2.31 change 2 applied to v2.33): the page could
    not be read, or shows neither the firm's phone nor its name."""
    site = gres.get("listing_website")
    why = gres.get("why") or ""
    if site and gres.get("outcome") == "listing website not confirmed" and (
            why.startswith("not readable") or why.startswith("neither a phone of the firm nor its name")):
        return site, "the firm's Google listing gives this website; not confirmed: %s" % why
    return None, None


def add_openai_step(firm, res, ask, lead_phones=frozenset()):
    """Spec v2.31 change 1: after the Brave searches accept nothing, one OpenAI web search. Returns
    (result, candidate_url, candidate_note); the result keeps Brave's queries and pages and adds the OpenAI ones."""
    import website_search_ai as AI
    try:
        ai = AI.search_firm_ai(firm, ask, lead_phones=lead_phones)
    except Exception as exc:  # noqa: BLE001 — the Brave result stands
        res["queries"] = res["queries"] + [{"q": "openai web search", "error": str(exc)[:300]}]
        return res, None, None
    out = dict(res)
    out["queries"] = res["queries"] + [{"q": "openai web search", "answer": ai.get("answer"),
                                        "candidates": ai.get("candidates")}]
    out["tried"] = res["tried"] + [dict(t, step="openai") for t in ai.get("tried") or []]
    if ai.get("website"):
        out.update(outcome="website found", website=ai["website"], method="openai web search, " + ai["method"],
                   why=ai["why"])
        return out, None, None
    if ai.get("outcome") == "model said none":
        out["outcome"] = "model said none"
    cand, note = AI.unconfirmed_candidate(ai)
    return out, cand, note


def is_directory_record(firm, has_website, has_google, holders, has_facebook=False):
    """Spec v2.30 change 3. Returns 'generic name', 'shared lead number' or None. A firm with an own website,
    a Google listing or a Facebook page (Meta place or page link) is a firm (Tim 2026-12-19): with no website
    it is scored as a no-website firm (s.5)."""
    if has_website or has_google or has_facebook:
        return None
    if D.is_generic_name(firm["name"], firm.get("town")):
        return "generic name"
    phones = [norm_phone(p) for p in firm["phones"]]
    if D.shared_lead_number([p for p in phones if p], holders, norm_text(firm["name"])):
        return "shared lead number"
    return None


# ---------------------------------------------------------------------------
# Database side
# ---------------------------------------------------------------------------

def load_firms(cur, ids, like):
    base = """select f.firm_id, f.name, f.website_url, f.unique_primary_phone, coalesce(f.town, 'Houston'),
                     f.google_place_id, f.firm_status, f.notes,
                     (f.meta_place_id is not null or f.facebook_page_url is not null),
                     (select a.access_reason from audits a where a.firm_id = f.firm_id
                       order by a.checked_at desc limit 1)
              from firms f"""
    if ids:
        cur.execute(base + " where f.firm_id = any(%s) order by f.firm_id", (ids,))
    else:
        cur.execute(base + """ where f.firm_id in (select m.firm_id from agent_run_firms m join agent_runs r using (run_id)
                                  where r.query_id like %s) order by f.firm_id""", (like,))
    rows = cur.fetchall()
    firms = []
    for fid, name, site, phone, town, gpid, status, notes, has_fb, reason in rows:
        cur.execute("select phone from firm_phones where firm_id = %s", (fid,))
        phones = [phone] + [r[0] for r in cur.fetchall()]
        phones = list(dict.fromkeys(p for p in (norm_phone(x) for x in phones if x) if p))
        if not phones and phone:   # '832-304-4489 / 832-304-4458'
            phones = list(dict.fromkeys(p for p in (norm_phone(x) for x in re.split(r"[/,;]", phone)) if p))
        firms.append({"firm_id": fid, "name": name, "website": site, "phones": phones, "town": town,
                      "google_place_id": gpid, "has_facebook": bool(has_fb), "status": status, "notes": notes, "access_reason": reason})
    return FA.attach(cur, firms)


def needs_search(f):
    if f["status"] in ("permanently closed", "temporarily closed"):
        return False, "closed"
    if not f["website"]:
        return True, "no website on record"
    if D.is_directory_url(f["website"]):
        return True, "website on record is a directory or shared page"
    if (f["access_reason"] or "") in REPLACEABLE:
        return True, "website on record read %s" % f["access_reason"]
    return False, "has a website"


def phone_holders(cur, firm_id, phones):
    holders = {}
    for p in phones:
        # unique_primary_phone can hold two numbers ('832-304-4489 / 832-304-4458'), so match on contained digits.
        cur.execute("""select distinct f.name from firms f left join firm_phones fp on fp.firm_id = f.firm_id
                       where f.firm_id <> %s and (regexp_replace(coalesce(f.unique_primary_phone, ''), '\\D', '', 'g') like %s
                                                  or fp.phone = %s)""",
                    (firm_id, "%" + p + "%", p))
        holders[p] = {norm_text(r[0]) for r in cur.fetchall()}
    return holders


def domain_holder(cur, firm_id, url):
    cur.execute("""select firm_id, name from firms where firm_id <> %s and website_url is not null
                   and public.website_host(website_url) = public.website_host(%s::text) limit 1""", (firm_id, url))
    return cur.fetchone()


def ensure_table(cur):
    cur.execute("""create table if not exists public.website_searches (
                     id bigserial primary key, firm_id text not null references public.firms(firm_id),
                     searched_at timestamptz not null default now(), reason text, outcome text not null,
                     website_found text, method text, why text, queries jsonb, tried jsonb,
                     directory_listings jsonb, directory_rule text, spec_version text default '2.30')""")


def main():
    from db import connect
    if not os.environ.get("BRAVE_SEARCH_API_KEY"):
        print("BRAVE_SEARCH_API_KEY not set")
        return 1
    dry = os.environ.get("DRY_RUN") == "1"
    ids = [x.strip() for x in os.environ.get("RUN_FIRM_IDS", "").split(",") if x.strip()]
    like = os.environ.get("QUERY_LIKE", "hvac-houston-77002-%")
    count = {"searched": 0, "website found": 0, "no own website found": 0, "directory listing": 0,
             "back to firm": 0, "held by another firm": 0, "merged": 0, "skipped": 0, "unconfirmed candidate": 0}
    from aisharc_harness.evidence import google_places as GP
    gkey = GP.api_key() if os.environ.get("WEBSITE_SEARCH_GOOGLE", "1") != "0" else None
    if gkey:
        print("Google listing website step on (Spec v2.33)")
    ask = None
    if os.environ.get("OPENAI_API_KEY") and os.environ.get("WEBSITE_SEARCH_OPENAI", "1") != "0":
        import openai_shopping_query as OQ
        import website_search_ai as AI
        model = OQ.pick_model(dict(OQ.PROVIDERS["openai"]), "openai")
        ask, _ = AI.make_ask(model)
        print("OpenAI web search step on (model %s, Spec v2.31)" % model)
    with connect() as con, con.cursor() as cur:
        if not dry:
            ensure_table(cur)
            con.commit()
        firms = load_firms(cur, ids, like)
        print("%d firms (%s)" % (len(firms), "dry run" if dry else "writing"))
        for f in firms:
            go, why_search = needs_search(f)
            if not go:
                count["skipped"] += 1
                print("%s: skipped (%s)" % (f["firm_id"], why_search))
                continue
            count["searched"] += 1
            holders = phone_holders(cur, f["firm_id"], f["phones"])
            leads = {p for p, names in holders.items() if any(n != norm_text(f["name"]) for n in names)}
            candidate = cand_note = None
            gres = google_step(f, gkey, leads) if gkey else None
            if gres and gres.get("website"):
                # Spec v2.33: the website on the firm's Google listing, confirmed by rule (a) or (b), is the first step.
                res = {"outcome": "website found", "website": gres["website"],
                       "method": "Google listing website, " + (gres.get("method") or ""), "why": gres.get("why"),
                       "queries": [{"q": "Google listing", "searches": gres.get("queries"), "listing": gres.get("listing"),
                                    "listing_website": gres.get("listing_website")}],
                       "tried": [], "directory_listings": []}
            else:
                res = search_firm(f, lead_phones=leads)
                if gres:
                    res["queries"] = [{"q": "Google listing", "searches": gres.get("queries"), "listing": gres.get("listing"),
                                       "listing_website": gres.get("listing_website"), "outcome": gres.get("outcome"),
                                       "why": gres.get("why")}] + res["queries"]
                    candidate, cand_note = google_candidate(gres)
            if gres and gres.get("listing") and gres["listing"].get("matched_on") == "phone" and not dry:
                # The listing is the firm's by phone (the audit's own rule): keep its place ID if none is recorded.
                cur.execute("update firms set google_place_id = %s where firm_id = %s and google_place_id is null",
                            (gres["listing"]["place_id"], f["firm_id"]))
            if not res["website"] and ask:
                res, ai_cand, ai_note = add_openai_step(f, res, ask, leads)
                if not candidate:
                    candidate, cand_note = ai_cand, ai_note
            site = res["website"]
            note = None
            if site:
                held = domain_holder(cur, f["firm_id"], site)
                if held and norm_text(held[1]) != norm_text(f["name"]):
                    count["held by another firm"] += 1
                    res["outcome"] = "held by another firm"
                    res["why"] = "%s is the website of %s (%s); not written" % (site, held[0], held[1])
                    # Spec v2.31 change 2: kept as an unconfirmed candidate, and a possible duplicate for the lookup.
                    candidate, cand_note = site, "found by the website search (%s) but on record for %s (%s): " \
                        "possible duplicate, not confirmed as this firm's" % (res.get("method"), held[0], held[1])
                    site = None
                elif held:
                    count["merged"] += 1
                    res["outcome"] = "same firm as %s" % held[0]
                    print("%s: same name and website as %s -> merged" % (f["firm_id"], held[0]))
                    if not dry:
                        cur.execute("update agent_run_firms set firm_id = %s, matched_firm = %s, match_status = 'matched' "
                                    "where firm_id = %s", (held[0], held[1], f["firm_id"]))
                        cur.execute("update firms set merged_from = coalesce(merged_from, '[]'::jsonb) || to_jsonb(%s::text) "
                                    "where firm_id = %s", (f["firm_id"], held[0]))
                        cur.execute("update firms set notes = concat_ws(' ', notes, %s::text) where firm_id = %s",
                                    ("Merged into %s by the website search of %s (same name and website); no longer audited."
                                     % (held[0], TODAY), f["firm_id"]))
                    site = None
                else:
                    count["website found"] += 1
                    if f["website"]:
                        note = "Previous website %s (%s) replaced by the website search of %s (Spec v2.31)." % (
                            f["website"], f["access_reason"] or "directory or shared page", TODAY)
                    else:
                        note = "Website found by the website search of %s (%s; Spec v2.31)." % (TODAY, res["method"])
            else:
                count["no own website found"] += 1 if res["outcome"] == "no own website found" else 0
            if candidate and res["outcome"] in ("no own website found", "model said none"):
                res["outcome"] = "unconfirmed candidate"
            if candidate:
                count["unconfirmed candidate"] += 1
            rule = None
            if res["outcome"] in ("no own website found", "held by another firm", "unconfirmed candidate", "model said none"):
                keeps_site = bool(f["website"]) and not D.is_directory_url(f["website"])
                rule = is_directory_record(f, keeps_site, bool(f["google_place_id"]), holders, f["has_facebook"])
            print("%s: %s%s%s%s | %d searches, %d pages read, %d directory pages"
                  % (f["firm_id"], res["outcome"], (" " + res["website"]) if res["website"] else "",
                     (" candidate " + candidate) if candidate else "",
                     (" -> DIRECTORY LISTING (%s)" % rule) if rule else "",
                     len(res["queries"]), len(res["tried"]), len(res["directory_listings"])))
            if dry:
                continue
            cur.execute("""insert into public.website_searches (firm_id, reason, outcome, website_found, method, why,
                             queries, tried, directory_listings, directory_rule)
                           values (%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb,%s)""",
                        (f["firm_id"], why_search, res["outcome"], res["website"] or candidate, res["method"],
                         res["why"] or cand_note,
                         json.dumps(res["queries"]), json.dumps(res["tried"]), json.dumps(res["directory_listings"]), rule))
            if candidate and not site:
                cur.execute("update firms set website_candidate_url = %s, website_candidate_note = %s where firm_id = %s",
                            (candidate, "%s (website search of %s, Spec v2.31)" % (cand_note, TODAY), f["firm_id"]))
            elif site:
                cur.execute("update firms set website_candidate_url = null, website_candidate_note = null where firm_id = %s",
                            (f["firm_id"],))
            if site:
                cur.execute("""update firms set website_url = %s, verification_status = 'verified',
                                 notes = concat_ws(' ', notes, %s::text) where firm_id = %s""", (site, note, f["firm_id"]))
                if f["status"] == DIRECTORY_STATUS:
                    cur.execute("update firms set firm_status = null where firm_id = %s", (f["firm_id"],))
                    count["back to firm"] += 1
            elif rule:
                count["directory listing"] += 1
                cur.execute("""update firms set firm_status = %s, last_checked_date = current_date,
                                 notes = concat_ws(' ', notes, %s::text) where firm_id = %s""",
                            (DIRECTORY_STATUS, "Directory listing, not a firm (%s; website search of %s, Spec v2.31)."
                             % (rule, TODAY), f["firm_id"]))
            elif f["status"] == DIRECTORY_STATUS and (f["google_place_id"] or f["has_facebook"]):
                cur.execute("update firms set firm_status = null where firm_id = %s", (f["firm_id"],))
                count["back to firm"] += 1
            con.commit()
    print("done: %s" % ", ".join("%s %d" % kv for kv in count.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())


def recheck_main():
    """RUN_TASK=website_recheck (writes nothing): read again every website the search accepted since SINCE
    (default 2026-12-20) and judge it by the current rule; prints RECHECK lines."""
    from db import connect
    since = os.environ.get("SINCE", "2026-12-20")
    with connect() as con, con.cursor() as cur:
        cur.execute("""select distinct on (w.firm_id) w.firm_id, w.website_found, w.method from website_searches w
                        where w.outcome = 'website found' and w.searched_at >= %s order by w.firm_id, w.searched_at desc""", (since,))
        rows = cur.fetchall()
        ids = [r[0] for r in rows]
        firms = {f["firm_id"]: f for f in load_firms(cur, ids, "%")}
        keep = drop = 0
        for fid, url, method in rows:
            f = firms.get(fid)
            if not f:
                print("RECHECK %s: firm not loaded" % fid)
                continue
            page = read_page(url, f["name"])
            ok, how, why = judge(f, page)
            keep += ok
            drop += not ok
            print("RECHECK %s | %s | was %s | now %s | %s" % (fid, url, method, "ACCEPT " + (how or "") if ok else "REJECT", why))
        print("done: %d still accepted, %d rejected" % (keep, drop))
    return 0
