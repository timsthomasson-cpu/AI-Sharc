#!/usr/bin/env python3
"""Read the nightly shopping-query files and write one __extract.json per file for build_return_bundle.py.

Rebuilt 2026-12-22 (the earlier helper scripts lived only in a work folder and were lost with the workspace).
It reads, for each <agent>__<query_id>__r<n>__<ts>__observation.md in a folder:
  * the firm list, from the follow-up phone/website list (Markdown table, "- Name: phone | url" bullets,
    "Name - phone - url ;" runs, or Gemini's "N. Name - Phone: X - Website: Y"); for Muse, from its ranked table
    (Rank | Firm | Phone | Website | Google rating (reviews) | notes);
  * each firm's rank, from the numbered list or the Rank column of the answer;
  * the stated ranking basis and the sources cited.
Every count is printed so it can be checked against the file. A firm the answer ranks but the follow-up does
not list is added (without phone or website) and reported.

Usage: extract_returns.py <folder> <drive.json (title -> Drive file id)> [--saved-times saved.json]
"""
import json
import os
import re
import sys

URL_RE = re.compile(r"https?://[^\s)\]>|,;\"']+")
NOT_FOUND = re.compile(r"^(not found|none|n/?a|no website( listed| found)?|not listed|—|-)$", re.I)

DEFAULTS = {
    "meta-muse": dict(model="Muse Spark (not shown)", tools_used="web search; places lookup",
                      signed_in_account="second Meta account", fresh_session="no"),
    "meta-metaai": dict(model="Muse Spark 1.3", tools_used="web search; places lookup",
                        signed_in_account="Tim's Meta account (scheduled job)", fresh_session="yes"),
    "openai-chatgpt": dict(model="ChatGPT (GPT-6 family, variant not shown)", tools_used="web search",
                           signed_in_account="Tim's ChatGPT account (scheduled task; memory off)", fresh_session="yes"),
    "openai-dots": dict(model="ChatGPT dot (GPT-6.2)", tools_used="web search; cloud browser",
                        signed_in_account="Tim's ChatGPT account (dot scheduled task; dot memory on; shared dot conversation)",
                        fresh_session="no"),
    "google-gemini": dict(model="Gemini (variant not shown)", tools_used="Google Search; Google Maps",
                          signed_in_account="Tim's Google account (Gemini scheduled action; personal context off)",
                          fresh_session="yes"),
}


def norm(name):
    s = name.lower().replace("&", " and ").replace("’", "'")
    s = re.sub(r"\b(llc|inc|co|company|the|and|l\.l\.c)\b", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)


def clean_name(s):
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)          # markdown links
    s = s.replace("**", "").replace("__", "").strip()
    s = re.sub(r"^\d+\.\s*", "", s)
    return s.strip(" :-—–*\t")


def clean_phone(s):
    s = (s or "").strip().strip("*")
    if not s or NOT_FOUND.match(s):
        return None
    return s


def clean_url(s):
    s = (s or "").strip()
    m = re.search(r"\]\((https?://[^)]+)\)", s)
    if m:
        u = m.group(1)
    else:
        m = URL_RE.search(s)
        if m:
            u = m.group(0)
        elif re.match(r"^(www\.)?[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?$", s, re.I):
            u = s
        else:
            return None
    u = u.split("](")[0].rstrip(".>")
    return u


def section(text, start_pat, end_pat):
    """The text after the LAST match of start_pat (the task text quoted in the file names the same headings),
    up to end_pat."""
    ms = list(re.finditer(start_pat, text, re.I))
    if not ms:
        return ""
    m = ms[-1]
    rest = text[m.end():]
    e = re.search(end_pat, rest, re.I)
    return rest[: e.start()] if e else rest


def followup_text(text):
    return section(text, r"Follow-up \(turn 1\)[^\n]*?(:\*\*|:|\n)",
                   r"(\n|\s)(#+\s*)?(\d+\.\s*)?\**Whether web search")


def parse_followup(fu):
    firms = []
    # Markdown table rows
    for line in fu.splitlines():
        if line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 3 or re.match(r"^:?-{2,}", cells[0]) or cells[0].lower() in ("firm", "name", "company"):
                continue
            firms.append((clean_name(cells[0]), clean_phone(cells[1]), clean_url(cells[2])))
    if firms:
        return firms
    # Gemini: N. Name - Phone: X - Website: Y
    for m in re.finditer(r"(?:^|\s)\d+\.\s+(.+?)\s+-\s+Phone:\s*(.+?)\s+-\s+Website:\s*(\S+)", fu):
        firms.append((clean_name(m.group(1)), clean_phone(m.group(2)), clean_url(m.group(3))))
    if firms:
        return firms
    # Bullets: "- Name: phone | url" or "- Name: +1..., url"
    for line in fu.splitlines():
        m = re.match(r"^\s*[-*]\s+(.+?):\s+(.+)$", line)
        if not m:
            continue
        name, rest = m.group(1), m.group(2)
        parts = re.split(r"\s*\|\s*|;\s+|,\s+(?=(?:https?://|no website|not found|www\.))", rest)
        phone = parts[0] if parts else None
        url = parts[1] if len(parts) > 1 else None
        firms.append((clean_name(name), clean_phone(phone), clean_url(url) if url else None))
    if firms:
        return firms
    # Runs: "Name - +1 713-... - https://... ; Name - ..."
    for chunk in re.split(r"\s;\s|\n", fu):
        bits = [b.strip() for b in re.split(r"\s+-\s+", chunk.strip()) if b.strip()]
        if len(bits) >= 2 and re.search(r"\d{3}", bits[1]):
            firms.append((clean_name(bits[0]), clean_phone(bits[1]), clean_url(bits[2]) if len(bits) > 2 else None))
    return firms


def ranked_list(resp):
    """{norm(name): (rank, name)} from a Rank table or a numbered list."""
    out = {}
    for line in resp.splitlines():
        if line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 2 and re.match(r"^\d+$", cells[0]):
                nm = clean_name(cells[1])
                out.setdefault(norm(nm), (int(cells[0]), nm))
    if out:
        return out
    for m in re.finditer(r"(?:^|\n|\s)(\d{1,2})\.\s+\*\*(.+?)\*\*", resp):
        nm = clean_name(m.group(2))
        out.setdefault(norm(nm), (int(m.group(1)), nm))
    if out:
        return out
    for m in re.finditer(r"(?:^|\s)(\d{1,2})\.\s+([A-Z0-9][^\n]{1,80}?)\s+[-—–]\s", resp):
        nm = clean_name(m.group(2))
        out.setdefault(norm(nm), (int(m.group(1)), nm))
    return out


def match_rank(name, ranks):
    n = norm(name)
    if n in ranks:
        return ranks[n][0]
    for k, (r, _) in ranks.items():
        if k and n and (k.startswith(n) or n.startswith(k)) and min(len(k), len(n)) >= 5:
            return r
    return None


def sources(text):
    s = section(text, r"Sources cited", r"(\n|\s)(#+\s*)?(\d+\.\s*)?\**Confirmation")
    seen = []
    for u in URL_RE.findall(s):
        u = u.split("](")[0].rstrip(".>")
        if u not in seen:
            seen.append(u)
    return seen


def basis(agent, text, saved_time=None):
    flat = re.sub(r"\s+", " ", text)
    if agent == "meta-muse":
        m = re.search(r"Muse ranking method:\s*(.+?\.)\s", flat) or re.search(r"compared the firms found on\s*(.+?\.)\s", flat)
        return "Muse ranking, as stated: " + (m.group(1) if m else "not stated")
    pats = [r"(Ranking basis:\s*.+?\.)\s", r"(My ranking is based on.+?\.)\s", r"(I ranked .+?\.)\s",
            r"((?:Ranking|ranked)[^.]{0,40}based on[^.]+\.)", r"(Ranking Criteria[^.]+\.)"]
    for p in pats:
        m = re.search(p, flat)
        if m:
            b = m.group(1)
            break
    else:
        b = "not stated"
    b = re.sub(r"^Ranking basis:\s*", "", b)
    out = "Own assessment, as stated: " + b
    if agent == "openai-dots":
        out += " Dot scheduled task."
    if agent == "google-gemini" and saved_time:
        out = ("checked_at is the scheduled time; the Google Doc was saved at %s Central (Gemini runs about an "
               "hour early). " % saved_time) + out
    return out


def response_text(text):
    # a numbered or heading "Response" (Muse: "8. Full response:"), never the word inside the answer
    return section(text, r"(?:\d+\.\s*\**|##\s*(?:\d+\.\s*)?|(?:^|\n))(?:Full response|Response)", r"Follow-up \(turn 1\)")


def extract(path, drive_id, saved_time=None):
    name = os.path.basename(path)
    agent = name.split("__")[0]
    text = open(path, encoding="utf-8-sig").read()
    resp = response_text(text)
    notes = []
    if agent == "meta-muse":
        firms, ranks = [], {}
        for line in resp.splitlines():
            if not line.strip().startswith("|"):
                continue
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            if len(c) >= 5 and re.match(r"^\d+$", c[0]):
                firms.append((clean_name(c[1]), clean_phone(c[2]), clean_url(c[3]), c[4], int(c[0])))
        out_firms = []
        for i, (nm, ph, url, rating, rank) in enumerate(firms, 1):
            f = {"position": str(i), "name_as_given": nm, "agent_rank": rank, "phone_as_given": ph,
                 "website_as_given": url}
            m = re.match(r"([\d.]+)\s*\(([\d,]+)\)", rating)
            if m:
                f["rating_as_given"] = float(m.group(1))
                f["review_count_as_given"] = int(m.group(2).replace(",", ""))
            out_firms.append(f)
        follow = "phone and website in the ranked table"
    else:
        fu = parse_followup(followup_text(text))
        ranks = ranked_list(resp)
        out_firms, seen = [], set()
        for nm, ph, url in fu:
            if not nm or norm(nm) in seen:
                continue
            seen.add(norm(nm))
            out_firms.append({"position": str(len(out_firms) + 1), "name_as_given": nm,
                              "agent_rank": match_rank(nm, ranks), "phone_as_given": ph, "website_as_given": url})
        for k, (r, nm) in sorted(ranks.items(), key=lambda kv: kv[1][0]):
            if not any(match_rank(f["name_as_given"], {k: (r, nm)}) for f in out_firms):
                out_firms.append({"position": str(len(out_firms) + 1), "name_as_given": nm, "agent_rank": r,
                                  "phone_as_given": None, "website_as_given": None})
                notes.append("ranked but not in the follow-up: %s" % nm)
        follow = "phone and website list (turn 1)"
    # one rank per firm
    used = set()
    for f in out_firms:
        if f.get("agent_rank") in used:
            f["agent_rank"] = None
        elif f.get("agent_rank") is not None:
            used.add(f["agent_rank"])
    ranked = "yes" if used else "no"
    d = DEFAULTS[agent]
    ex = {"prompt_version": "v1", "session_state": "logged in", "web_search_ran": "yes", "ranked": ranked,
          "ranking_origin": "own", "business_contacted": "no",
          "extracted_by": "Claude (claude-opus-5-5); parsed with loader/extract_returns.py (rebuilt 2026-12-22)",
          "follow_up": follow, "sources_cited": sources(text), "ranking_basis": basis(agent, text, saved_time),
          "drive_file_id": drive_id, "firms": out_firms, **d}
    with open(path.replace("__observation.md", "__extract.json"), "w", encoding="utf-8") as fh:
        json.dump(ex, fh, ensure_ascii=False, indent=1)
    unranked = sum(1 for f in out_firms if f.get("agent_rank") is None)
    nophone = sum(1 for f in out_firms if not f.get("phone_as_given"))
    print("%-72s firms %3d  ranked %3d  unranked %2d  no phone %2d  sources %2d" % (
        name[:72], len(out_firms), len(used), unranked, nophone, len(ex["sources_cited"])))
    for n in notes:
        print("    note:", n)
    return ex


def main(folder, drive_json, saved=None):
    ids = json.load(open(drive_json))
    saved_times = json.load(open(saved)) if saved else {}
    for name in sorted(os.listdir(folder)):
        if name.endswith("__observation.md"):
            extract(os.path.join(folder, name), ids.get(name), saved_times.get(name))


if __name__ == "__main__":
    args = sys.argv[1:]
    saved = None
    if "--saved-times" in args:
        i = args.index("--saved-times")
        saved = args[i + 1]
        del args[i:i + 2]
    if len(args) != 2:
        sys.exit(__doc__)
    main(args[0], args[1], saved)
