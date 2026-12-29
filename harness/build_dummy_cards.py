#!/usr/bin/env python3
"""Render the dummy (sample-data) Preliminary and Final Report Cards.

Rev 6, 2026-12-29 — Audit Specification v2.36 (wording approved by Tim
2026-12-29, claude/docs-revision-draft-v2.36.md): an Item AI Sharc could not
re-check today but read well in the last 45 days keeps that result, shown on
the Final card with 'as of <date>' (the dummy firm: C5.1 hours, as of
1 Dec 2026). The Preliminary card is unchanged apart from the revision.

Rev 4, 2026-12-21 — written from Audit Specification v2.34 (plan approved by
Tim 2026-12-21, claude/docs-revision-draft-v2.34.md): points allocation v5
(31 Items, bands A 60+, B 45-59, C 30-44, D below 30), new Items C2.5-C2.8,
C5.3 and C7.5, C1.2 moved to suggestion S18, C1.3 retired, S17 Facebook
pages, the area cap retired and the strong-listing C, read gaps on AI Sharc's
side shown as 'Not checked yet' (Rev 5, v2.35: not counted, total scaled), and the 0-point Items (C6.1, G1,
G6.2) shown as suggestions (Tim 2026-12-21). Rev 3 (2026-12-01) followed
v2.15; Rev 2 (2026-11-28) followed v2.14. Rebuilt from the Rev 1
PDFs of 2026-11-19 (governing/originals/), which were WeasyPrint renders of
the same template as the website sample cards; the CSS below is that
template's CSS with the Grade F colours removed.

The dummy firm (Example Heating & Air Conditioning, Example Town, TX 75000)
is fictional. Its item results are chosen to land in Grade C (30-44 points),
as Spec section 11 requires; every subtotal is computed from ITEMS below and
checked by reconcile() before anything is written.

Output (default):
  governing/originals/AI_Sharc - Preliminary Report Card - Dummy Data - 2026-12-29 - Rev 6.pdf
  governing/originals/AI_Sharc - Final Report Card - Dummy Data - 2026-12-29 - Rev 6.pdf

Run with WeasyPrint 70.0 installed:
    python harness/build_dummy_cards.py [--html-only] [--out DIR]
    python harness/build_dummy_cards.py --flag no-readable-website --out /tmp/x
    python harness/build_dummy_cards.py --flag identity-not-confirmed --out /tmp/x
The --flag variants are for checking the capped-grade template text only;
they are never written to governing/originals.
"""
import argparse
import html
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT_DEFAULT = os.path.join(REPO, "governing", "originals")

CARD_REV = "Rev. 6 — 2026-12-29"
FILE_DATE = "2026-12-29"
FILE_REV = "Rev 6"
SPEC_VERSION = "2.36"
HARD_RULES_VERSION = "2026-11-28"

FIRM = "Example Heating & Air Conditioning"
TOWN = "Example Town"
TOWN_ZIP = "Example Town, TX 75000"
PHONE = "(555) 555-0100"
WEBSITE = "https://example.com/"
SERVICE_PAGE = "https://example.com/service-areas/example-town-texas/"
META_PLACE_ID = "555555555555555"
DATE_PERFORMED = "21 December 2026"

# Ranking context (dummy). Percentile = firms below / eligible, rounded up.
RANK = 314
ELIGIBLE = 1043

# ---------------------------------------------------------------------------
# Template CSS (Rev 1 / website sample template; no Grade F colours).
# ---------------------------------------------------------------------------
CSS = r"""@page { size: Letter; margin: 0.6in 0.7in; background: #F8FAFC; }
html { background: #F8FAFC; }
body { background: #F8FAFC; font-family: 'Liberation Sans', 'Nimbus Sans', Arial, sans-serif;
  color: #334155; font-size: 11pt; line-height: 1.45; margin: 0; }
.banner { background: #124073; border-radius: 10px; color: #fff; padding: 16px 24px 18px; margin-bottom: 18px; }
.banner .kicker { font-size: 10pt; letter-spacing: 3px; font-weight: bold; }
.banner .row { display: flex; justify-content: space-between; align-items: baseline; }
.banner h1 { font-size: 26pt; margin: 2px 0 0; line-height: 1.1; }
.banner .rev { font-size: 10pt; font-weight: normal; }
tr { break-inside: avoid; }
.key, .key-title { break-inside: avoid; }
.key-title { break-after: avoid; }
.card { background: #fff; border-radius: 10px; padding: 16px 22px 18px; margin-bottom: 18px; }
h2.sec { color: #124073; font-size: 13pt; letter-spacing: 1.5px; text-transform: uppercase;
  border-bottom: 1px solid #D9E2EC; padding-bottom: 6px; margin: 0 0 10px; }
p { margin: 0 0 10px; }
p.muted { color: #475569; }
p.small { color: #64748B; font-size: 8pt; }
.gatesummary { font-size: 20pt; font-weight: bold; text-align: center; margin: 10px 0 0; }
.gatesummary.pass { color: #10B981; }
.gatesummary.fail { color: #EF4444; }
table { border-collapse: collapse; width: 100%; }
.company td { border: 1px solid #fff; background: #F0F9FF; padding: 8px 10px; vertical-align: top; }
.company td.lbl { color: #64748B; font-size: 10pt; width: 14%; }
.company td.val { color: #0F172A; font-weight: bold; width: 36%; }
.grade-block { text-align: center; margin: 6px 0 18px; }
.grade-block .lbl { color: #000000; font-weight: bold; font-size: 13.75pt; letter-spacing: 3px; }
.grade-block .circle { width: 92px; height: 92px; border: 4px solid #0284C7; border-radius: 50%;
  color: #0284C7; font-size: 44pt; font-weight: bold; line-height: 84px; margin: 10px auto 0; }
.grade-block .circle.gA, .grade-block .circle.gB { border-color: #10B981; color: #10B981; }
.grade-block .circle.gC { border-color: #EAB308; color: #EAB308; }
.grade-block .circle.gD { border-color: #F59E0B; color: #F59E0B; }
.sectiongrade { text-align: center; font-size: 44pt; font-weight: bold; line-height: 1; margin: 6px 0 28px; }
.sectiongrade-lbl { color: #64748B; font-weight: bold; font-size: 11pt; letter-spacing: 3px; text-align: center; margin: 10px 0 4px; }
.sectiongrade.gA, .sectiongrade.gB { color: #10B981; }
.sectiongrade.gC { color: #EAB308; }
.sectiongrade.gD { color: #F59E0B; }
.rows td { padding: 9px 4px; vertical-align: top; border: none; }
.rows td.name { font-weight: bold; color: #0F172A; width: 30%; }
.rows td.check { color: #475569; }
.rows td.res { text-align: right; font-weight: bold; white-space: nowrap; width: 11%; }
.pass { color: #10B981; } .fail { color: #EF4444; }
.complete { color: #10B981; } .suggested { color: #ED7D31; }
.grows td { padding: 8px 4px; vertical-align: middle; border: none; }
.grows td.cat { font-weight: bold; color: #0F172A; width: 30%; }
.grows td.item { color: #334155; padding-left: 16px; width: 30%; }
.grows td.barp { width: 44%; }
.grows td.pts { text-align: center; color: #475569; white-space: nowrap; }
.grows td.res { text-align: right; font-weight: bold; white-space: nowrap; width: 11%; }
.grows td.res.subtotal { color: #124073; }
.bar { background: #F1F5F9; border-radius: 6px; height: 10px; }
.bar .fill { height: 10px; border-radius: 6px; }
.key { width: auto; font-size: 8pt; line-height: 1.2; margin: 0 auto 14px;
  border: 1.5pt solid #124073; }
.key th { color: #124073; text-align: left; padding: 3px 8px 3px 0; }
.key td { padding: 3px 8px 3px 0; border-bottom: 1px solid #E2E8F0; }
.key th:first-child, .key td:first-child { padding-left: 16px; }
.key th:last-child, .key td:last-child { padding-right: 16px; }
.key td.g { font-weight: bold; color: #0F172A; }
.key-title { color: #124073; font-weight: bold; font-size: 11pt; text-align: center; margin: 14px 0 6px; }
.score { text-align: center; color: #124073; font-weight: bold; font-size: 24pt; margin: 12px 0 4px; }
.score.gA, .score.gB { color: #10B981; }
.score.gC { color: #EAB308; }
.score.gD { color: #F59E0B; }
.websitereadable { text-align: center; font-size: 22pt; font-weight: bold; margin: 14px 0 10px; }
.websitereadable.pass { color: #10B981; }
.websitereadable.fail { color: #EF4444; }
.reviewstars { text-align: center; font-size: 22pt; font-weight: bold; margin: 0 0 10px; }
.reviewstars .stars { color: #EAB308; }
.reviewdetail { color: #124073; font-weight: bold; }
.callout { background: #F0F9FF; border-left: 4px solid #0284C7; border-radius: 0 8px 8px 0;
  padding: 14px 18px; margin-bottom: 18px; }
.callout h3 { color: #0369A1; font-size: 13pt; margin: 0 0 4px; }
.callout p { margin: 0; }
.rankdonut { text-align: center; margin: 4px 0 2px; }
.rankdonut svg { display: block; margin: 0 auto; }
.rankline { font-weight: bold; color: #124073; font-size: 12pt; margin: 6px 0 2px; }
.ranklabel { font-size: 9.5pt; color: #64748B; margin: 2px 0 0; }
.rankcaveat { font-size: 9.5pt; color: #475569; margin: 2px 0 0; }
.cta { background: #0284C7; border-radius: 10px; color: #fff; text-align: center;
  padding: 16px; margin: 28px 0 18px; }
.cta .t { font-size: 14pt; font-weight: bold; }
.cta .s { font-size: 11pt; margin-top: 2px; }
.ranking-suggestions td { padding: 9px 4px; vertical-align: top; border: none; }
.ranking-suggestions td.name { font-weight: bold; color: #0F172A; width: 30%; }
.ranking-suggestions td.sugg { color: #475569; }
.obs { color: #10B981; } .rec { color: #ED7D31; }
h2.cat { color: #124073; font-size: 16pt; margin: 0 0 8px; }
h3.issue { font-size: 14pt; color: #0F172A; margin: 14px 0 6px; }
h3.fix { font-size: 13pt; color: #124073; margin: 10px 0 4px; }
pre.code { font-family: 'Liberation Mono', 'DejaVu Sans Mono', monospace; font-size: 9.5pt;
  background: #F8FAFC; border-radius: 6px; padding: 10px 12px; margin: 0 0 10px;
  white-space: pre-wrap; word-wrap: break-word; color: #0F172A; }
.review td { padding: 6px 8px 6px 0; border-bottom: 1px solid #E2E8F0; vertical-align: top; }
.review td.lbl { font-weight: bold; color: #0F172A; width: 32%; }
.review th { color: #124073; text-align: left; padding: 4px 8px 4px 0; }
.check { color: #334155; }
p.price b { color: #0F172A; }
.capnote { background: #FFF7ED; border-left: 4px solid #F59E0B; border-radius: 0 8px 8px 0;
  padding: 10px 14px; margin: 0 0 18px; color: #334155; }
.capnote b { color: #B45309; }"""

CATEGORIES = [
    ("Reputation", 9), ("Area Coverage", 42), ("Credentials and Trust", 8),
    ("Pricing and Warranty", 15), ("Hours and Active Status", 4),
    ("Identity and Contact", 8), ("Machine Readability", 14)]

# (code, category, Section 3 label, points, passed) — points allocation v5 (Spec v2.25 s.6), 31 Items.
ITEMS = [
    ("C1.1", "Reputation", "C1.1 rating and review count readable", 1, True),
    ("C1.4", "Reputation", "C1.4 review volume — at least 100 reviews on one "
     "independent platform", 8, True),
    ("C2.1", "Area Coverage", "C2.1 service-area page naming town and ZIP", 16, True),
    ("C2.2", "Area Coverage", "C2.2 install and repair listed separately on that page", 2, False),
    ("C2.3", "Area Coverage", "C2.3 brands and system types served on that page", 2, False),
    ("C2.4", "Area Coverage", "C2.4 unique primary phone and booking route on that page", 1, True),
    ("C2.5", "Area Coverage", "C2.5 searched town named on the website", 2, True),
    ("C2.6", "Area Coverage", "C2.6 11 or more places within 25 miles named", 8, False),
    ("C2.7", "Area Coverage", "C2.7 a ZIP within 10 miles named", 5, False),
    ("C2.8", "Area Coverage", "C2.8 firm located within 10 miles of the searched ZIP", 6, True),
    ("C3.1", "Credentials and Trust", "C3.1 single consistent applicable state licence "
     "number published — no licence number published on the website", 3, False),
    ("G6.1", "Credentials and Trust", "G6.1 Google Business Profile matches — "
     "Google Business Profile, " + FIRM, 1, True),
    ("G6.2", "Credentials and Trust", "G6.2 Meta place matches — Meta place "
     + META_PLACE_ID, 0, True),
    ("G6.3", "Credentials and Trust", "G6.3 Yelp listing matches — no Yelp listing found", 2, False),
    ("C3.3", "Credentials and Trust", "C3.3 insurance stated on the website", 2, False),
    ("C4.2", "Pricing and Warranty", "C4.2 diagnostic fee in dollars", 7, False),
    ("C4.3", "Pricing and Warranty", "C4.3 free-estimate status for install, stated separately", 1, False),
    ("C4.4", "Pricing and Warranty", "C4.4 free-estimate status for repair, stated separately", 1, False),
    ("C4.5", "Pricing and Warranty", "C4.5 financing stated on the website", 5, False),
    ("C4.6", "Pricing and Warranty", "C4.6 warranty: parts and labour years stated", 1, False),
    ("C5.1", "Hours and Active Status", "C5.1 day-by-day hours readable", 2, True),
    ("C5.2", "Hours and Active Status", "C5.2 hours, 24-hour, weekend, and emergency "
     "status consistent across sources", 1, True),
    ("C5.3", "Hours and Active Status", "C5.3 24-hour service stated", 1, False),
    ("C6.1", "Identity and Contact", "C6.1 one unique primary phone number everywhere", 0, True),
    ("C6.2", "Identity and Contact", "C6.2 founding year and business lineage "
     "consistent across sources", 8, False),
    ("G1", "Identity and Contact", "G1 exact name", 0, True),
    ("C7.1", "Machine Readability", "C7.1 AI crawler access", 1, False),
    ("C7.2", "Machine Readability", "C7.2 key facts readable without JavaScript", 7, False),
    ("C7.3", "Machine Readability", "C7.3 LocalBusiness structured data", 3, False),
    ("C7.4", "Machine Readability", "C7.4 sitemap", 1, False),
    ("C7.5", "Machine Readability", "C7.5 readable website", 2, True),
]

# Items worth 0 points (C6.1, G1, G6.2): shown in Section 6 as suggestions, not in Section 3 (Tim 2026-12-21).
ZERO_POINT = {"C6.1", "G1", "G6.2"}
# Items the audit could not read for a reason on AI Sharc's side (Spec v2.25 read gaps): listed under
# 'Not checked yet — we will re-check' with no fix (Spec s.8); from v2.35 they cost no points and the
# total is scaled to 100 over the points checked. AI Sharc re-reads them (PC reader).
# Items AI Sharc could not re-check today but read well in the last 45 days (Spec v2.36 s.4.3 rule 2c):
# the earlier result is kept and scored as it was, shown on the Final card with 'as of <date>'.
CARRIED_OVER = {"C5.1": "1 Dec 2026"}
UNREAD_OUR_SIDE = {"C7.1": "Our read of your robots.txt file timed out (no answer to the audit server). "
                           "We will read it again from a second network; there is nothing for you to fix."}

GRADING_KEY = [
    ("A", "60 points or more"),
    ("B", "45–59 points"),
    ("C", "30–44 points; also a firm with no readable website whose Google or Yelp "
          "listing shows 4.5 stars or more on 100 or more reviews"),
    ("D", "Below 30 points; also every other firm flagged No readable website, and every "
          "firm whose identity is not confirmed, whatever its points"),
]

# Firm-side Inability to Access Website Reasons (Spec 4.1.1) — what the card
# says when the firm is flagged No readable website.
ACCESS_REASONS = {
    "NO-WEBSITE": ("No website was found for the firm after the full search set.",
                   "Publish your own website with your name, phone, address, services "
                   "and service area."),
    "CERT-INVALID": ("The website’s security certificate is expired or invalid, so "
                     "the site cannot be read over HTTPS.",
                     "Renew the TLS certificate."),
    "PARKED": ("The domain shows a parking or domain-for-sale page instead of your site.",
               "Restore your site at the domain."),
    "DEAD": ("The domain does not resolve or the server does not respond.",
             "Restore your hosting and DNS."),
    "SUSPENDED": ("The hosting account is suspended.", "Restore the hosting account."),
    "WRONG-CONTENT": ("The website address returns content for a different business, "
                      "or a generic page with no firm identity.",
                      "Correct the website address on your listings, or publish your "
                      "own site at it."),
    "BLOCKED": ("The site refused both read methods (the HTML the server returns and "
                "the rendered page in a browser).",
                "Allow the audit crawler and the answer/search crawlers Shopping Agents use."),
    "JS-ONLY": ("Neither read method returned readable content: the page needs "
                "JavaScript and the rendered read also failed.",
                "Publish a plain-text version of the service page, or reduce the "
                "JavaScript so the service, area, phone and hours are readable."),
}


def esc(s):
    return html.escape(s, quote=False)


def ordinal(n):
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return "%d%s" % (n, suf)


def ceil_div_pct(a, b):
    return -(-a * 100 // b)


# ---------------------------------------------------------------------------
# Scoring — computed, never typed in.
# ---------------------------------------------------------------------------
class Score:
    def __init__(self, flags):
        self.flags = flags
        self.cat = {}
        for name, avail in CATEGORIES:
            items = [i for i in ITEMS if i[1] == name]
            self.cat[name] = (sum(i[3] for i in items if i[4]), avail)
        self.earned = sum(e for e, _ in self.cat.values())
        # Spec v2.35 s.8: Items not checked on AI Sharc's side are left out; scaled, rounded half up.
        self.checked = 100 - sum(i[3] for i in ITEMS if i[0] in UNREAD_OUR_SIDE)
        self.total = (self.earned * 200 + self.checked) // (2 * self.checked)
        self.high = sum(1 for i in ITEMS if not i[4] and i[3] > 0 and i[0] not in UNREAD_OUR_SIDE)
        band = ("A" if self.total >= 60 else "B" if self.total >= 45
                else "C" if self.total >= 30 else "D")
        d_caps = {"no-readable-website", "identity-not-confirmed"} & set(flags)
        self.capped = bool(d_caps)
        # Strong listing (Spec v2.25): no readable website, but a confirmed Google or Yelp
        # listing at 4.5 stars or more on 100 or more reviews -> C.
        strong = "strong-listing" in flags and "identity-not-confirmed" not in flags
        self.grade = "C" if strong else ("D" if d_caps else band)
        self.percentile = ceil_div_pct(ELIGIBLE - RANK, ELIGIBLE)


def reconcile(sc):
    assert len(ITEMS) == 31, len(ITEMS)
    assert len({i[0] for i in ITEMS}) == 31
    assert {i[0] for i in ITEMS if i[3] == 0} == ZERO_POINT
    for name, avail in CATEGORIES:
        got = sum(i[3] for i in ITEMS if i[1] == name)
        assert got == avail, (name, got, avail)
    assert sum(a for _, a in CATEGORIES) == 100
    assert sum(sc.cat[n][0] for n, _ in CATEGORIES) == sc.earned
    if not sc.flags:
        assert sc.grade == "C" and 30 <= sc.total <= 44, (sc.grade, sc.total)


def band_color(p):
    return "#E53935" if p < 25 else "#FB8C00" if p < 50 else "#0288D1" if p < 75 else "#2E7D32"


# ---------------------------------------------------------------------------
# Shared blocks
# ---------------------------------------------------------------------------
def head(title):
    return ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>AI Sharc — '
            + title + '</title><style>\n' + CSS + '\n</style></head><body>'
            '<div class="banner"><div class="kicker">AI SHARC</div><div class="row">'
            '<h1>' + title + '</h1><span class="rev">' + CARD_REV + '</span></div></div>')


def company():
    rows = [("Company name", FIRM, "Company address",
             "123 Example Street, Example Town, TX 75000"),
            ("Unique primary phone", PHONE, "Primary Business Category",
             "HVAC Contractor (Google); Heating, Ventilating &amp; Air Conditioning "
             "Service (Meta)"),
            ("Services tested", "AC installation and repair, as separate services",
             "Town and ZIP searched", TOWN_ZIP),
            ("Date performed", DATE_PERFORMED, "Meta Place ID", META_PLACE_ID)]
    out = ['<div class="card"><h2 class="sec">Company Info</h2><table class="company">']
    for a, b, c, d in rows:
        b = b if "&amp;" in b else esc(b)
        d = d if "&amp;" in d else esc(d)
        out.append('<tr><td class="lbl">%s</td><td class="val">%s</td><td class="lbl">%s'
                   '</td><td class="val">%s</td></tr>' % (a, b, c, d))
    out.append('<tr><td class="lbl">Primary email</td><td class="val" colspan="3">'
               'info@example.com</td></tr></table></div>')
    return "".join(out)


def cap_statement(sc):
    """Why the grade is capped (Spec 5, 6.6, 8). Empty when not capped."""
    out = []
    if "strong-listing" in sc.flags and "no-readable-website" in sc.flags:
        out.append('<p class="capnote"><b>Grade C — strong listing.</b> A Shopping Agent '
                   'cannot read your website, but your Google listing is confirmed with 4.5 '
                   'stars or more on 100 or more reviews, so the grade is C. Your total is '
                   + str(sc.total) + ' of 100 points. See Section 2 for what to fix so a '
                   're-check can read the site.</p>')
        return "".join(out)
    if "no-readable-website" in sc.flags:
        out.append('<p class="capnote"><b>Grade capped at D — No readable website.</b> '
                   'Your total is ' + str(sc.total) + ' of 100 points; the grade is D '
                   'whatever the total, because a Shopping Agent cannot read your website. '
                   'See Section 2 for the reason and what to fix so a re-check can read '
                   'the site.</p>')
    if "identity-not-confirmed" in sc.flags:
        out.append('<p class="capnote"><b>Grade capped at D — identity not confirmed.</b> '
                   'Your website could not be confirmed as your own business: it names a '
                   'different business from your listings, and no phone number, street '
                   'address or licence number ties it to them. Your total is '
                   + str(sc.total) + ' of 100 points; the grade is D whatever the total. '
                   'To fix it, publish your own business name, phone and address on the '
                   'website, matching your listings.</p>')
    return "".join(out)


def section1(sc):
    return ('<div style="height:14px"></div><h2 class="sec">SECTION 1: FINAL SCORE</h2>'
            '<div class="grade-block"><div class="lbl">OVERALL GRADE</div>'
            '<div class="circle g' + sc.grade + '">' + sc.grade + '</div></div>'
            + cap_statement(sc))


SECTION2_INTRO = (
    "Website Access checks that your website can be reached and read by a Shopping "
    "Agent, in two ways: the page as the server sends it, then the page as a browser "
    "shows it. If a Shopping Agent cannot read your site, it cannot recommend you from "
    "it. A readable website earns no points by itself. If there is no website, or the "
    "site cannot be read for a reason on your side — an invalid certificate, a parked, "
    "dead or suspended domain, content for a different business, or a block that stops "
    "both ways of reading it — you are still scored on what can be checked on your "
    "listings, your grade is capped at D, and this card carries the flag No readable "
    "website (a firm whose Google or Yelp listing shows 4.5 stars or more on 100 or more "
    "reviews is graded C instead). A firm that is closed is not audited and receives no "
    "Report Card.")


def section2(sc):
    out = ['<div class="card"><h2 class="sec">SECTION 2: WEBSITE ACCESS</h2>'
           '<p class="muted">' + esc(SECTION2_INTRO) + '</p><div style="height:14px"></div>']
    if "no-readable-website" in sc.flags:
        code = sc.flags["no-readable-website"]
        meaning, fix = ACCESS_REASONS[code]
        out.append('<p class="websitereadable fail">✗ No readable website</p>'
                   '<p class="muted"><b>Reason (' + code + '):</b> ' + esc(meaning) +
                   (' <b>Grade C (strong listing).</b>' if "strong-listing" in sc.flags
                    else ' <b>Grade capped at D.</b>') + ' <b>What to fix so a re-check can read the '
                   'site:</b> ' + esc(fix) + '</p>')
    else:
        out.append('<p class="websitereadable pass">✓ Website readable.</p>')
    out.append('</div>')
    return "".join(out)


def bar_row(n, name, sc):
    e, a = sc.cat[name]
    pct = round(e * 100 / a)
    color = "#10B981" if e == a else "#EF4444"
    return ('<tr><td class="cat">%d. %s</td><td class="barp"><div class="bar"><div '
            'class="fill" style="width: %d%%; background: %s;"></div></div></td>'
            '<td class="res subtotal">%d of %d points</td></tr>' % (n, name, pct, color, e, a))


def score_block(sc):
    cats = ", ".join("%s %d of %d" % (n, sc.cat[n][0], sc.cat[n][1]) for n, _ in CATEGORIES)
    return ('<div style="height:14px"></div><p class="score g' + sc.grade + '">Score: '
            + str(sc.total) + ' / 100</p>'
            + ('<p class="muted" style="text-align:center">Scaled from %d of the %d points we could '
               'check.</p>' % (sc.earned, sc.checked) if sc.checked < 100 else '')
            + '<p class="muted" style="text-align:center">'
            'High Priority issues: ' + str(sc.high) + '</p>'
            '<p class="muted">Category points: ' + cats + '.</p>')


def grading_key():
    out = ['<div class="key-title">Grading key</div><table class="key"><tr><th>Grade</th>'
           '<th>Meaning</th></tr>']
    for g, m in GRADING_KEY:
        out.append('<tr><td class="g">' + g + '</td><td>' + esc(m) + '</td></tr>')
    out.append('</table>')
    return "".join(out)


def donut(sc):
    p = sc.percentile
    color = band_color(p)
    flag = ""
    if "no-readable-website" in sc.flags:
        flag = " — flag: No readable website"
    elif "identity-not-confirmed" in sc.flags:
        flag = " — flag: identity not confirmed"
    return ('<div class="rankdonut"><svg viewBox="0 0 120 120" width="132" height="132">'
            '<circle cx="60" cy="60" r="50" fill="none" stroke="#E2E8F0" stroke-width="10"/>'
            '<circle cx="60" cy="60" r="50" fill="none" stroke="' + color + '" '
            'stroke-width="10" stroke-dasharray="%.1f 314.2" transform="rotate(-90 60 60)" '
            'stroke-linecap="round"/><text x="60" y="58" text-anchor="middle" font-size="16" '
            'font-weight="bold" fill="%s">%s</text><text x="60" y="76" text-anchor="middle" '
            'font-size="9" fill="#64748B">Percentile</text></svg>'
            '<p class="ranklabel">AI Sharc audit percentile among the firms assessed.</p>'
            '<p class="rankline">%s of %d eligible in the service area%s</p>'
            '<p class="rankcaveat">This score is a point in time and can constantly change, '
            'based on your score and the scores of the companies that were scored in your '
            'service area. Your ranking will move with customer location, requests, and the '
            'competitor set included. Your grade is the steadier guide.</p></div>'
            % (p / 100.0 * 314.2, color, ordinal(p), ordinal(RANK), ELIGIBLE, flag))


HARD_RULES = (
    "How pass and fail are decided (hard rules, version " + HARD_RULES_VERSION + "): An "
    "item passes only if it meets its stated criteria exactly, with the source and date "
    "shown; there is no partial credit and no ‘close enough’. Each item is Pass or Fail "
    "and worth the points shown; a passed item earns its full points, a failed item earns "
    "0. A category’s score is the sum of the points of the items in it that passed. The "
    "total is out of 100. Pass with warning counts as a pass: the item meets its criteria, "
    "but a note is shown with it. Where AI Sharc could not read something for a reason on "
    "our side (for example our request timed out), the item is listed under ‘Not checked "
    "yet — we will re-check’: it costs you nothing, there is nothing for you to fix, and we "
    "read it again automatically. Your total is then the points you earned scaled to 100 "
    "over the points we could check. Two "
    "conditions cap the grade at D whatever the points: No readable website (no website, "
    "or a website that cannot be read for a reason on the firm’s side) and identity not "
    "confirmed (the website names a different business from the listings, and no phone "
    "number, street address or licence number ties them). A firm with no readable website "
    "whose Google or Yelp listing shows 4.5 stars or more on 100 or more reviews is graded "
    "C. When a condition applies, the card shows the total points and states why. None "
    "applies to this firm. A closed firm is not audited and receives no Report Card. The "
    "ranking suggestions — C3.2 BBB, the three items worth no points (one phone number "
    "everywhere, exact name, Meta place), and the eighteen Section 6 suggestions S1 to S18 "
    "— are recommendations, not scored, and never change your grade. A ranking suggestion "
    "is shown as complete only where public evidence directly proves it; otherwise it is "
    "shown as suggested.")

REVISION_NOTE = (
    "Revision note (dummy card): Rev. 6 — 2026-12-29 — Audit Specification v2.36: an item "
    "we could not re-check today but read in the last 45 days keeps that earlier result, "
    "shown with the date we read it (‘as of <date>’). Rev. 5 — 2026-12-21 — Audit Specification v2.35: items "
    "AI Sharc could not check on its own side are listed under ‘Not checked yet — we will "
    "re-check’ and cost no points; the total is scaled to 100 over the points checked (the "
    "dummy firm: 40 of the 99 points checked, 40 / 100). Rev. 4 — 2026-12-21 — Audit "
    "Specification v2.34: points "
    "allocation v5 (31 items, 100 points: Area Coverage 42 with the new items C2.5 to C2.8, "
    "C5.3 24-hour service and C7.5 readable website); grade bands A 60+, B 45–59, C 30–44, "
    "D below 30; the Area not confirmed cap retired and the strong-listing C added; C1.2 "
    "rating figures moved to suggestion S18 and C1.3 complaint pattern retired; S17 Facebook "
    "pages added; items worth no points (C6.1, G1, G6.2) shown as suggestions; items AI "
    "Sharc could not read on its own side shown as not checked; BBB is not "
    "read, so C3.2 is a suggestion only. The dummy firm scores 40 of 100, Grade C. Rev. 3 — "
    "2026-12-01 — Specification v2.15 (S14 to S16, the area cap, the C2.1 fix from the area "
    "search terms). Rev. 2 — 2026-11-28 — Specification v2.14. All data on this card is "
    "fictional.")


def notes(prelim):
    second = ("High Priority counts are issue counts, not fix-list row counts: one issue "
              "per row, so a row bundling two issues counts as two." if prelim else
              "High Priority counts are issue counts, not fix-list row counts.")
    if prelim:
        third = ("To prove improvement, re-run the same shopping query, same category, same "
                 "town and ZIP, on a new date, and record the new approximate ranking. If the "
                 "category score improves but the approximate ranking does not, the report "
                 "card must be recalibrated for that market.")
    else:
        third = ("Your approximate ranking will move with customer location, requests, and "
                 "the competitor set included. Your grade is the steadier guide, because it "
                 "is what you control — except Reputation volume, which builds over time. If "
                 "your grade improves but your approximate ranking does not, the Report Card "
                 "will be recalibrated for that market — you will not be blamed for a guide "
                 "that no longer matches shopping.")
    return ('<div class="card"><h2 class="sec">NOTES AND LIMITS</h2><p class="small">This '
            'report card does not guarantee inclusion or a ranking in any AI recommendation. '
            'It only measures AI Shopping Health on the evidence checked, for the query, '
            'town, and ZIP above, on the date performed.</p><p class="small">' + esc(second) +
            '</p><p class="small">' + esc(third) + '</p><p class="small">' + esc(HARD_RULES) +
            '</p><p class="small">' + esc(REVISION_NOTE) + '</p></div>')


# ---------------------------------------------------------------------------
# Preliminary
# ---------------------------------------------------------------------------
def preliminary(sc):
    out = [head("Preliminary Report Card"), company(), section1(sc), section2(sc)]
    out.append('<div class="card"><h2 class="sec">SECTION 3: AI SHOPPING HEALTH AUDIT GRADE'
               '</h2><p class="muted">This grade shows the quality and accessibility of the '
               'data on your website. Each item is Pass or Fail and worth the points shown; a '
               'category’s score is the sum of the points of the items in it that passed, and '
               'the total is out of 100. Categories are shown in the order they impact a '
               'Shopping Agent’s ability to utilize your website.</p><p class="muted">The '
               'table below shows each category with its points subtotal. The Final Report '
               'Card will include: individual items contributing to each category, how each '
               'item is evaluated, and all suggested fixes.</p><table class="grows">')
    for n, (name, _) in enumerate(CATEGORIES, 1):
        out.append(bar_row(n, name, sc))
    out.append('</table>' + score_block(sc) +
               '<p class="muted">Each item is Pass or Fail and worth the points shown. A '
               'category’s score is the sum of the points of the items in it that passed. The '
               'total is out of 100.</p>' + grading_key() + '</div>')
    out.append('<div class="card"><h2 class="sec">SECTION 4: WHERE YOUR AI SHOPPING HEALTH '
               'GRADE RANKS IN YOUR SERVICE AREA</h2><p class="muted">Your AI Shopping Health '
               'Audit Grade in the previous section gives you a fixed letter grade based on how '
               'your website scores based on a set of fixed requirements. Your AI Shopping '
               'Health Audit Ranking shows how you compare to the other companies in your '
               'specialty and service area. Here is where your ranking stands.</p></div>')
    out.append(donut(sc))
    out.append('<div style="height:28px"></div><div class="cta"><div class="t">Click Here to '
               'receive your Final Report</div><div class="s">Includes suggested actions to '
               'Increase Your Ranking and an in depth analysis of your Customer Reviews</div>'
               '</div>')
    out.append(notes(True))
    out.append('</body></html>')
    return "".join(out)


# ---------------------------------------------------------------------------
# Final — Section 4 content (finding, why, exact fix) per failed item.
# ---------------------------------------------------------------------------
DEV = "If you do not edit your website yourself, ask your website developer to "
SP = SERVICE_PAGE
AREA_TERMS = ("75000", "Example Town, TX", "Old Town", "Riverside", "Example County")
FIXES = {
    "C2.1": (
        "Example Town, TX 75000 is not named on the service-area page or on any other page "
        "of the website that was read. The site names only a wider region. Source: " + SP +
        ". Status: Fail.",
        "Shopping Agents decide whether you serve a ZIP from a few place terms: the ZIP, the "
        "name people use for the area, the town, and where you are based. A wider region or "
        "a long ZIP list alone is weak evidence, so the agent leaves you out.",
        "Publish a page for the area you serve that names it the way customers search: "
        "“Example Town, TX 75000” and “Old Town” in the page title and first paragraph. Link "
        "it from your service-area page and your home page. On that page, say where your "
        "technicians are dispatched from and how quickly you reach the area. List the "
        "neighbouring areas you also serve — Riverside and the rest of Example County. Name "
        "the area together with your urgent services, such as “same-day AC repair in Old "
        "Town”. Do not rely on a region name or a long ZIP list alone: shopping agents treat "
        "both as weak evidence that you serve 75000. Search terms for this area: "
        + ", ".join(AREA_TERMS) + ". Fixing this item is worth 16 points. " + DEV +
        "publish the page and link it."),
    "C2.6": (
        "The website names 4 places within 25 miles of 75000 (Example Town, Old Town, "
        "Riverside and Example County); 11 or more are needed. Source: " + SP + " and the "
        "pages linked from it. Status: Fail.",
        "Shopping Agents check whether a firm serves the user’s own neighbourhood. A firm "
        "that names the towns and neighbourhoods around it is matched to more searches.",
        "On your service-area page, list the towns and neighbourhoods you actually serve "
        "within about 25 miles — at least 11 — by name, for example as a short list with a "
        "line about each. Do not list places you do not serve. Fixing this item is worth 8 "
        "points. " + DEV + "publish the list on the service-area page."),
    "C2.7": (
        "No ZIP code within 10 miles of 75000 is named on the website, and 75000 itself is "
        "named only in an image. Source: " + SP + ". Status: Fail.",
        "Many shoppers search by ZIP code, and a Shopping Agent checks whether the firm "
        "names the ZIP or one close to it in text it can read.",
        "Name 75000 and the neighbouring ZIP codes you serve in the text of the service-area "
        "page — for example “We serve 75000, 75001 and 75002.” Fixing this item is worth 5 "
        "points. " + DEV + "add the ZIP codes to the page text."),
    "C2.2": (
        "The Example Town service page does not list AC installation and AC repair as "
        "separate services. Source: " + SP + ". Status: Fail.",
        "A Shopping Agent matches the user’s request — install or repair — to a service "
        "stated separately on the page. If the two are merged, or only one is named, the "
        "agent cannot tell which the firm offers.",
        "On the Example Town service page, list AC installation and AC repair as two "
        "separate services, in plain words — for example, “AC installation and replacement” "
        "and “AC repair” as separate lines. Fixing this item is worth 2 points. " + DEV +
        "publish the list on the service page."),
    "C2.3": (
        "The Example Town service page does not list the brands and system types served. "
        "Source: " + SP + ". Status: Fail.",
        "A Shopping Agent checks whether the firm serves the user’s brand and system type. "
        "Without that list on the service page, the agent cannot match the firm to the "
        "request.",
        "On the Example Town service page, list every brand and system type you actually "
        "serve — for example, central air, heat pump, and ductless mini-split, by brand — "
        "and remove any brand or system type you do not serve. Fixing this item is worth 2 "
        "points. " + DEV + "publish the list on the service page."),
    "C5.3": (
        "The website and listings do not state 24-hour or 24/7 service, although the hours "
        "page mentions emergency calls. Source: " + WEBSITE + ". Status: Fail.",
        "Shoppers with a broken system at night ask for 24-hour service, and an agent can "
        "only say a firm offers it if the website or a listing states it.",
        "If you offer 24-hour or 24/7 service, say so in those words on the website and on "
        "your Google listing. Do not state it if you do not offer it. Fixing this item is "
        "worth 1 point. " + DEV + "add the statement."),
    "C3.1": (
        "No applicable state licence number is published on the website or the Example Town "
        "service page. No Texas licence number was found. Source: " + WEBSITE + " and " + SP +
        ". Status: Fail.",
        "A licence number a Shopping Agent can read on the website is the check that the "
        "firm is licensed for the work. Without it, the agent cannot verify the licence, and "
        "the firm cannot be trusted for the job.",
        "Publish the single applicable state licence number on the Example Town service page "
        "and the home page — for a Texas HVAC contractor, the TDLR A/C contractor licence "
        "number (TACLA or TACLB) — exactly as it appears on the licence, and keep the same "
        "number everywhere it appears. Do not publish a different number on different pages. "
        "Fixing this item is worth 3 points. " + DEV + "publish the number on the service page."),
    "G6.3": (
        "No Yelp listing was found for " + FIRM + " through the Yelp Places API. The "
        "Google Business Profile (G6.1) and the Meta place " + META_PLACE_ID + " (G6.2) "
        "match. Source: Yelp search, " + DATE_PERFORMED + ". Status: Fail.",
        "Shopping Agents read listings outside your website to confirm you are a real, "
        "active firm with the same name and phone. Yelp is one of the sources they draw on; "
        "with no Yelp listing, an agent that uses Yelp cannot find you there.",
        "Create or claim your Yelp listing with the same name (" + FIRM + "), phone (" +
        PHONE + ") and category as your website. Fixing this item is worth 2 points. This "
        "is listing work, not a website change."),
    "C3.3": (
        "No statement that the firm is insured was found on the pages read. Source: " +
        WEBSITE + " and " + SP + ". Status: Fail.",
        "Customers ask whether a contractor is insured, and a Shopping Agent can only "
        "answer from what the website says. AI Sharc records the statement; there is no "
        "public register to check it against.",
        "If you are insured, say so on the website — for example, “Fully insured: general "
        "liability insurance” in the footer or on the Example Town service page. Naming the "
        "type of insurance is better, but any clear statement passes. Do not state cover you "
        "do not hold. Fixing this item is worth 2 points. " + DEV + "add the statement."),
    "C4.2": (
        "Repair page says “Call for diagnostic pricing” with no dollar figure. Source: " +
        SP + ". Status: Fail.",
        "A user comparing repair firms needs a dollar figure before booking, and a fee that "
        "differs on the phone from the website breaks trust at the point of booking.",
        "Publish the diagnostic fee in dollars on the repair page, state free-estimate "
        "status for install and for repair separately, and give staff the same fee and "
        "warranty terms on the phone as on the website, with quotes in writing before work. "
        "Fixing this item is worth 7 points. " + DEV + "publish the fee on the repair page."),
    "C4.3": (
        "The website does not state, separately, whether an install estimate is free or "
        "charged. Source: " + SP + ". Status: Fail.",
        "A user comparing install firms needs to know before booking whether the estimate is "
        "free. Stating it only for repair, or only in general, leaves the install question "
        "unanswered.",
        "On the Example Town service page, state separately whether an install estimate is "
        "free or charged — for example, “Install estimates: free” — as its own line, "
        "separate from the repair estimate. Fixing this item is worth 1 point. " + DEV +
        "publish the line on the service page."),
    "C4.4": (
        "The website does not state, separately, whether a repair estimate is free or "
        "charged. Source: " + SP + ". Status: Fail.",
        "A user comparing repair firms needs to know before booking whether the estimate is "
        "free. Stating it only for install, or only in general, leaves the repair question "
        "unanswered.",
        "On the Example Town service page, state separately whether a repair estimate is "
        "free or charged — for example, “Repair estimates: free” — as its own line, "
        "separate from the install estimate. Fixing this item is worth 1 point. " + DEV +
        "publish the line on the service page."),
    "C4.5": (
        "The website does not mention financing or payment plans on any page read. Source: "
        + WEBSITE + " and " + SP + ". Status: Fail.",
        "A new system is a large purchase, and users ask Shopping Agents which firms offer "
        "financing. An agent can only say so if the website states it.",
        "If you offer financing or payment plans, state it on the website — for example, "
        "“Financing available through [finance partner]; ask us about monthly payments.” "
        "Do not state financing you do not offer. Utility and tax rebates are a separate "
        "suggestion (Section 6). Fixing this item is worth 5 points. " + DEV +
        "add the statement."),
    "C4.6": (
        "The Example Town service page states new-system parts 10 years / manufacturer, but "
        "states no labour warranty years. Only one of parts and labour is stated. Source: "
        + SP + ". Status: Fail.",
        "For a user, the simplest test is “what do I pay if it breaks in year 4?” Labour is "
        "the real differentiator between installers, and a Shopping Agent cannot compare "
        "warranty value when the labour years are missing.",
        "Publish your warranty on the Example Town service page (or a warranty page linked "
        "from it) with a number of years for both parts and labour:<br>"
        "1. Parts (or manufacturer equipment): __ years<br>"
        "2. Labour: __ years<br>"
        "Use the real numbers, for example “Parts: 10 years (manufacturer). Labour: 2 years "
        "(" + FIRM + ").” Fixing this item is worth 1 point. Other warranty details — "
        "repair warranty, registration, transfer to a new owner, and how to claim — are "
        "optional, and are suggested in Section 6. If you do not publish to your website "
        "yourself, ask your website developer to publish the warranty on the service page."),
    "C6.2": (
        "No founding year is published on the website, and the business lineage is not "
        "stated consistently across sources. Source: " + WEBSITE + ". Status: Fail.",
        "A founding year and a clear lineage let a Shopping Agent match the website to "
        "listings as the same business and judge how long it has traded. A missing or "
        "conflicting year leaves the match uncertain.",
        "Publish one founding year on the website, and state the business lineage through "
        "any rebrand or rename, so the old and new names map to the same firm. Keep the same "
        "year and lineage on the website and listings. Fixing this item is worth 8 points. "
        + DEV + "publish the year and lineage on the website."),
    "C7.2": (
        "The service, the town and ZIP, the unique primary phone, and the hours on the home "
        "page and the Example Town service page are rendered only after JavaScript runs; "
        "they are not present in the HTML returned without executing JavaScript. Source: "
        + WEBSITE + " and " + SP + ". Status: Fail.",
        "Shopping agents read the page as it is served. If the service, the town and ZIP, "
        "the phone, and the hours only appear after JavaScript runs, an agent that does not "
        "run scripts cannot see them, and the firm cannot be matched to the user's query.",
        "Ask your website developer to put the service, the town and ZIP (" + TOWN_ZIP +
        "), the unique primary phone " + PHONE + ", and the hours directly in the HTML the "
        "server sends for the home page and the Example Town service page, so they are "
        "readable without executing JavaScript. Right now these facts only appear after "
        "JavaScript runs, so a shopping agent that does not run scripts cannot see them. "
        "This is a website-code change, not a text edit you can make yourself: the "
        "developer needs to render the facts on the server or add them as plain HTML in the "
        "page. Keep the JavaScript version for users; the plain HTML is what AI Sharc "
        "checks, and what a shopping agent that does not run scripts can read. Fixing this "
        "item is worth 7 points."),
    "C7.3": (
        "No LocalBusiness or HVACBusiness JSON-LD was found on the home page or the Example "
        "Town service page. Source: " + WEBSITE + " and " + SP + ". Status: Fail.",
        "Structured data gives a shopping agent a machine-readable form of the firm, the "
        "phone, the address, the area served, and the hours, so it can check them against "
        "the visible page. Without structured data, the agent may need to compare the "
        "visible text with other sources.",
        "Add a LocalBusiness (or HVACBusiness) JSON-LD block to the home page and the "
        "Example Town service page, naming the firm, the unique primary phone, the address, "
        "the area served, and the opening hours, matching the visible page exactly. Fixing "
        "this item is worth 3 points. Sample block for your implementer to adapt — replace "
        "every [PLACEHOLDER] with your firm's own details, and do not publish it with the "
        "placeholders still in it. AI Sharc does not put this code on your site; that is "
        "for you or your own implementer."),
    "C7.4": (
        "No XML sitemap was found at https://example.com/sitemap.xml, and the Example Town "
        "service page is not listed in a sitemap. Source: https://example.com/sitemap.xml. "
        "Status: Fail.",
        "A sitemap tells shopping agents and search crawlers which pages exist, including "
        "the town service page. Without one, a new or changed service page may not be found.",
        "First check whether your platform already creates one: WordPress at "
        "/wp-sitemap.xml (or /sitemap_index.xml with Yoast SEO or Rank Math), Shopify, Wix "
        "and Squarespace at /sitemap.xml. Confirm it loads and lists the Example Town "
        "service page. If there is no sitemap, publish one at https://example.com/sitemap.xml "
        "that lists the home page and the Example Town service page — for example, generate "
        "it with the free online generator at XML-Sitemaps.com (free for up to 500 pages) — "
        "keep it valid, record the lastmod date for each page, and regenerate or update it "
        "whenever a service page is added or changed. Fixing this item is worth 1 point."),
}

JSONLD = """<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "HVACBusiness",
  "name": "[FIRM NAME]",
  "telephone": "[PHONE]",
  "address": {
    "@type": "PostalAddress",
    "streetAddress": "[STREET ADDRESS]",
    "addressLocality": "[TOWN]",
    "addressRegion": "[STATE]",
    "postalCode": "[ZIP]"
  },
  "areaServed": "[TOWN, ZIP]",
  "openingHours": "[OPENING HOURS, e.g. Mo-Fr 08:00-17:00]"
}
</script>"""

C32 = (
    "AI Sharc does not read bbb.org (from Audit Specification v2.19). Status: Not checked — "
    "suggested. Source: none.",
    "Some customers check the Better Business Bureau before hiring, and an unanswered "
    "complaint there can cost a job even though it does not change your grade.",
    "Review and respond to any complaints on your BBB profile, and keep any BBB claim on "
    "your website the same as bbb.org shows. If the business is not on BBB, it can be added "
    "for free at https://www.bbb.org/get-listed.")

LLMS = ("<br># [FIRM NAME] — llms.txt<br># Services and service area, in plain words, for AI "
        "shopping agents.<br><br>## Services<br>- AC installation and replacement<br>- AC "
        "repair and maintenance<br>- [ADDITIONAL SERVICE]<br><br>## Service area<br>- [TOWN, "
        "ZIP]<br>- [ADDITIONAL TOWN, ZIP]<br><br>## Contact<br>- Phone: [PHONE]<br>- Website: "
        "[WEBSITE]")

# (name, suggestion html, observed?) — S1 to S18 plus the three 0-point Items, Spec 9.
SUGGESTIONS = [
    ("Booking and quote route",
     "Put verbiage on the website that explains exactly how to get a quote or book an "
     "appointment — call [unique primary phone], email [email address], or use the online "
     "form — and what happens next. For example: “Call us at [phone] or submit the form "
     "below; we will confirm your appointment time and send your quote in writing before "
     "work.” Make sure the form actually submits, the phone number matches the unique "
     "primary number everywhere, and any stated response time is met.", True),
    ("Availability",
     "Publish how a customer finds out your next available appointment and emergency "
     "response time. For example: “Next available appointments are shown when you book "
     "online, or call [phone] for today's availability; emergency calls are answered within "
     "[stated time].” Do not state a response time you do not meet. If you cannot publish "
     "live availability, state the route to get it (call or form) and the hours that route "
     "is monitored.", False),
    ("Price for this user",
     "Publish the diagnostic fee in dollars, and for installs either a price range by system "
     "type or the written-quote process. For example: “Diagnostic visit: $[fee]. For a new "
     "system, request a written quote — we will confirm system type, size, and price in "
     "writing before work.” State separately whether an install estimate is free or charged, "
     "and do not leave the customer to guess the fee from the phone call alone.", False),
    ("Brand and system coverage",
     "List every brand and system type you actually serve on the service page — for "
     "example, central air, heat pump, and ductless mini-split, by brand — and state parts "
     "availability. For example: “We stock common parts for [brands]; other parts are "
     "ordered within [number of days] and we will tell you the wait before work.” Remove any "
     "brand or system type you do not serve.", False),
    ("Service-area dispatch",
     "State dispatch reality on the service-area page. For example: “We dispatch to " +
     TOWN_ZIP + " within [window, for example same-day or next-day]; call [phone] to confirm "
     "today's dispatch window.” Remove any town you do not actually dispatch to, and make "
     "sure the page, Google, and Meta list the same towns.", False),
    ("Machine discovery (llms.txt)",
     "Publish an /llms.txt file at the root of your website listing your services and "
     "service area in plain words, so shopping agents can read what you do without parsing "
     "every page. Sample starter for your implementer to adapt — replace every "
     "[PLACEHOLDER] with your firm's own details. AI Sharc does not put this file on your "
     "site; that is for you or your own implementer." + LLMS, False),
    ("EPA 608 certification stated",
     "Your website states that your technicians are EPA 608 certified. Keep the statement "
     "on the website true and current, so a Shopping Agent asked about qualified "
     "technicians can quote it. For example: “All our technicians hold EPA Section 608 "
     "certification.”", True),
    ("Utility and tax rebates stated",
     "State the utility and tax rebates available on the systems you install, and link "
     "each programme’s own terms. For example: “Ask us about [utility] rebates and the "
     "federal tax credit for qualifying heat pumps.” Do not promise an amount you cannot "
     "confirm. Rebates are separate from financing.", False),
    ("Bing Places and Apple Maps listings",
     "Claim and complete your Bing Places and Apple Business Connect (Apple Maps) listings "
     "with the same name, phone, and category as your website. ChatGPT search draws on "
     "Bing, and Siri on Apple Maps. AI Sharc cannot yet check these listings automatically, "
     "so this stays a suggestion until it can.", False),
    ("Repair-or-replace guidance",
     "Publish plain guidance on when to repair and when to replace — for example, the age "
     "of the system, the repair cost compared with a new system, and the refrigerant it "
     "uses — so a Shopping Agent can answer a customer’s repair-or-replace question from "
     "your website.", False),
    ("Installation estimate contents",
     "State what an installation estimate covers: for each of permits, removal of the old "
     "unit, thermostat, and ductwork, say whether it is included. Put it next to your "
     "statement on whether install estimates are free, so a Shopping Agent can compare "
     "quotes on like terms.", False),
    ("Answers to sales-visit questions",
     "Answer common sales-visit questions on the website — for example, whether you do a "
     "load calculation before sizing a new system, and whether you inspect the ductwork — "
     "so a Shopping Agent can answer them without a visit.", False),
    ("Warranty details beyond C4.6",
     "Beyond the parts and labour years (item C4.6), you may also publish:<br>"
     "1. Repair parts __ years, repair labour __ years<br>"
     "2. Registration needed for full parts years? Yes/No, by __ days after install<br>"
     "3. Transferable to a new homeowner? Yes/No<br>"
     "4. How to claim: call us first at [unique primary phone], we will diagnose, tell you "
     "the labour cost before work, and order the part.<br>"
     "Full terms may be linked.", False),
    ("Location page for the searched area",
     "Publish a page whose title and main heading name the area the way customers search "
     "— for example “AC Repair in Old Town, Example Town, TX 75000” — and link it from your "
     "service-area page. Shopping Agents prefer a page about the area over a long list of "
     "ZIP codes.", False),
    ("Service area in structured data and llms.txt",
     "Name the ZIP codes and areas you serve in your LocalBusiness structured data "
     "(areaServed) and in your /llms.txt — for example 75000 and Old Town — not only the "
     "town. Shopping agents read both directly.", False),
    ("Listings show the same service area",
     "Set the same service area — the towns and ZIP codes on your website — on your Google "
     "Business Profile, Bing Places, Apple Business Connect and Yelp listings. AI Sharc "
     "cannot yet read listing service areas automatically, so this stays a suggestion "
     "until it can.", False),
    ("Facebook pages",
     "Your Meta place (Facebook page, Meta place " + META_PLACE_ID + ") shows your unique "
     "primary phone, but your website does not link to it. Add a link to your Facebook page "
     "on the website (for example in the footer), so a Shopping Agent can tie the page to "
     "your business.", False),
    ("Ratings agree across sources",
     "Your website says 4.9 stars, while your Google profile shows 4.6 on 1,234 reviews. Show "
     "the same figure as your Google profile, with the platform and count, or link to the "
     "profile instead of quoting a number.", False),
    ("One unique primary phone number everywhere (C6.1, worth no points)",
     "Your website, Google, Meta and Yelp show the same phone number, " + PHONE + ". Keep "
     "it that way when you change numbers.", True),
    ("Exact name (G1, worth no points)",
     "Your business name is the same on your website and listings. Keep it identical "
     "everywhere, including after any rebrand.", True),
    ("Meta place matches (G6.2, worth no points)",
     "Your Meta place matches your name, phone and category. Keep it current.", True),
]


def final(sc):
    out = [head("Final Report Card"), company(), section1(sc), section2(sc)]
    # Section 3
    out.append('<div class="card"><h2 class="sec">SECTION 3: AI SHOPPING HEALTH AUDIT GRADE'
               '</h2><p class="muted"><b>Each item is Pass or Fail and worth the points shown.'
               '</b> A category’s score is the sum of the points of the items in it that '
               'passed. The total is out of 100. The table below lists every item in every '
               'category, with a pass or fail and the points earned for each one. Exact fixes '
               'for each failed item are described in SECTION 4.</p><table class="grows">')
    for n, (name, _) in enumerate(CATEGORIES, 1):
        out.append(bar_row(n, name, sc))
        for code, cat, label, pts, ok in ITEMS:
            if cat != name or code in ZERO_POINT:
                continue
            if code in UNREAD_OUR_SIDE:
                out.append('<tr><td class="item">%s</td><td class="pts">not counted (%d of %d)</td>'
                           '<td class="res suggested">Not checked yet</td></tr>'
                           % (esc(label), 0, pts))
                continue
            res = "✓ Pass" if ok else "✗ Fail"
            if code in CARRIED_OVER:
                res += ", as of " + CARRIED_OVER[code]
            out.append('<tr><td class="item">%s</td><td class="pts">%d of %d points</td>'
                       '<td class="res %s">%s</td></tr>'
                       % (esc(label), pts if ok else 0, pts, "pass" if ok else "fail", esc(res)))
    out.append('</table>' + score_block(sc) + grading_key() + '</div>')
    # Section 4
    out.append('<div class="card"><h2 class="sec">SECTION 4: SUGGESTED FIXES TO AI SHOPPING '
               'HEALTH AUDIT</h2><p class="muted">Suggested fixes for every failed item, in '
               'Category order. Each fix names the failed item, what was found, why it '
               'matters, and the exact fix — and the points the item is worth. Categories with '
               'no failed items are marked ‘No fixes needed.’ Items we could not check '
               'for a reason on our side are listed under ‘Not checked yet — we will re-check’: '
               'these items could not be checked on our side; they are not a fault of yours, '
               'they cost you no points, and they are checked again at your next re-check. An '
               'item we could not re-check today but read in the last 45 days keeps that '
               'earlier result, shown with the date we read it (‘as of <date>’), until it is '
               'read again. The '
               'Ranking Suggestion C3.2 BBB carries no points. Item results '
               'for this example are dummy data, scored on points allocation v5 (Audit '
               'Specification v2.36).</p></div>')
    for n, (name, _) in enumerate(CATEGORIES, 1):
        e, a = sc.cat[name]
        out.append('<div class="card"><h2 class="cat">Category %d — %s — %d of %d points</h2>'
                   % (n, name, e, a))
        failed = [i for i in ITEMS if i[1] == name and not i[4] and i[0] not in ZERO_POINT
                  and i[0] not in UNREAD_OUR_SIDE]
        unread = [i for i in ITEMS if i[1] == name and i[0] in UNREAD_OUR_SIDE]
        if not failed:
            out.append('<p class="muted">No fixes needed.</p>')
        for code, cat, label, pts, ok in unread:
            out.append('<h3 class="issue">Not checked yet — we will re-check</h3>'
                       '<p class="muted">• ' + esc(label) + ': ' + esc(UNREAD_OUR_SIDE[code])
                       + ' Not counted in your score.</p>')
        for code, cat, label, pts, ok in ITEMS:
            if cat == name and code in CARRIED_OVER:
                out.append('<p class="muted">• ' + esc(label) + ': as of ' + esc(CARRIED_OVER[code])
                           + ' (not re-checked today). We will read it again at your next '
                           're-check.</p>')
        for code, cat, label, pts, ok in failed:
            finding, why, fix = FIXES[code]
            head_label = label.split(" — ")[0] if code in ("C3.1", "G6.3") else label
            out.append('<h3 class="issue">• Issue: ' + esc(head_label) +
                       ' <span class="fail">(✗ Fail)</span> — 0 of %d points</h3>' % pts)
            out.append('<p><b>Finding and evidence:</b> ' + esc(finding) + '</p>')
            out.append('<p><b>Why it matters:</b> ' + esc(why) + '</p>')
            fix_html = esc(fix).replace("&lt;br&gt;", "<br>")
            out.append('<h3 class="fix">Exact Fix</h3><p class="muted">' + fix_html + '</p>')
            if code == "C7.3":
                out.append('<pre class="code">' + esc(JSONLD) + '</pre>')
        if name == "Credentials and Trust":
            f, w, x = C32
            out.append('<h3 class="issue">• Ranking Suggestion: C3.2 BBB accreditation and '
                       'rating consistent with bbb.org — no points</h3>'
                       '<p><b>Finding and evidence:</b> ' + esc(f) + '</p><p><b>Why it '
                       'matters:</b> ' + esc(w) + '</p><h3 class="fix">Exact Fix</h3>'
                       '<p class="muted">' + esc(x) + '</p>')
        out.append('</div>')
    # Section 5
    out.append('<div class="card"><h2 class="sec">SECTION 5: WHERE YOUR AI SHOPPING HEALTH '
               'GRADE RANKS IN YOUR SERVICE AREA</h2></div>')
    out.append(donut(sc))
    # Section 6
    out.append('<div style="height:14px"></div><h2 class="sec">SECTION 6: SUGGESTIONS FOR '
               'INCREASING YOUR RANKING IN YOUR SERVICE AREA</h2><p class="muted">Your ranking '
               'will move with customer location, requests, and the competitor set. The '
               'ranking suggestions below do NOT count toward your %d/100 score or %s grade; '
               'they are advice on converting a recommendation into a job, marked COMPLETE or '
               'SUGGESTED only where checked, and they are not scored. The last three are '
               'items that carry no points.</p><div class="card">'
               '<table class="ranking-suggestions">' % (sc.total, sc.grade))
    for name, text, observed in SUGGESTIONS:
        out.append('<tr><td class="name">%s</td><td class="check">%s</td><td class="res %s">'
                   '%s</td></tr>' % (esc(name), text, "complete" if observed else "suggested",
                                     "COMPLETE" if observed else "SUGGESTED"))
    out.append('</table></div>')
    # Customer review analysis
    out.append('<div class="card" style="break-inside: avoid">'
               '<h2 class="sec">CUSTOMER REVIEW ANALYSIS</h2>'
               '<div style="height:10px"></div><p class="reviewstars"><span class="stars">'
               '★★★★★</span> <span class="reviewdetail">4.6 on 1,234 reviews (Google)</span>'
               '</p><p class="muted">Included in every after-payment report, even when no '
               'complaint pattern is found. This analysis is advice only: it does not change '
               'your points or create new issues.</p>'
               '<table class="review"><tr><th>Review result</th><th>Detail</th></tr>'
               '<tr><td class="lbl">Rating and review count</td><td>4.6 on 1,234 reviews '
               '(Google profile; website claims 4.9 — see the suggestion “Ratings agree '
               'across sources”)</td></tr>'
               '<tr><td class="lbl">Recurring complaint pattern</td><td>No pattern found — '
               'occasional price comments, each answered, no recurring unaddressed theme in '
               '1,234 reviews</td></tr><tr><td class="lbl">Positive themes</td><td>Prompt '
               'arrival, tidy work, clear explanation of options</td></tr><tr><td class="lbl">'
               'Response behaviour</td><td>Replies to most reviews within a week, with a '
               'specific resolution, not a generic reply</td></tr></table><p><b>Result: No '
               'pattern found.</b></p><div style="height:10px"></div><p class="muted">'
               '<b>Overall:</b> generally positive reviews — a comparatively good review '
               'profile. The recurring positive themes are prompt arrival, tidy work, and '
               'clear explanation of options.</p></div>')
    out.append(notes(False))
    out.append('</body></html>')
    return "".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT_DEFAULT)
    ap.add_argument("--html-only", action="store_true")
    ap.add_argument("--flag", choices=["no-readable-website", "identity-not-confirmed",
                                       "strong-listing"])
    ap.add_argument("--reason", default="NO-WEBSITE", choices=sorted(ACCESS_REASONS))
    args = ap.parse_args()
    flags = {}
    if args.flag == "no-readable-website":
        flags["no-readable-website"] = args.reason
    elif args.flag == "identity-not-confirmed":
        flags["identity-not-confirmed"] = True
    elif args.flag == "strong-listing":
        # No readable website, Google listing 4.5+ on 100+ reviews (Spec v2.25): grade C.
        flags["no-readable-website"] = args.reason
        flags["strong-listing"] = True
    if flags and os.path.abspath(args.out) == os.path.abspath(OUT_DEFAULT):
        sys.exit("--flag variants are test renders; pass --out to a scratch folder")
    sc = Score(flags)
    reconcile(sc)
    os.makedirs(args.out, exist_ok=True)
    for kind, fn in (("Preliminary", preliminary), ("Final", final)):
        base = "AI_Sharc - %s Report Card - Dummy Data - %s - %s" % (kind, FILE_DATE, FILE_REV)
        doc = fn(sc)
        if args.html_only:
            with open(os.path.join(args.out, base + ".html"), "w", encoding="utf-8") as fh:
                fh.write(doc)
            continue
        from weasyprint import HTML
        HTML(string=doc).write_pdf(os.path.join(args.out, base + ".pdf"))
    print("total %d / 100, grade %s, high %d, percentile %d, categories %s"
          % (sc.total, sc.grade, sc.high, sc.percentile,
             ", ".join("%s %d/%d" % (n, *sc.cat[n]) for n, _ in CATEGORIES)))


if __name__ == "__main__":
    main()
