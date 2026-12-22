"""AI Sharc rules engine — Spec v2.35 (100-point model, points allocation v5; v2.35: AI Sharc-side read gaps
left out of the score, total scaled over the points checked, unverified above 25 unchecked points).

v2.29 (Tim 2026-12-17): C1.2 rating consistency (0 points since v2.25) moves
to Ranking Suggestion S18; new audits are stamped '2.29' with 57 rows
(0/7/31/19). Points and bands unchanged.

v2.25 (decided by Tim 2026-12-15): 32 Items (C2.5 to C2.8, C5.3 and C7.5
added, scored from the place record and the firm list), points allocation
v5 (C1.2, G6.2, C6.1 and G1 at 0 points, kept as advice), bands A 60+,
B 45-59, C 30-44, D below 30, the area cap retired, the strong-listing C
for a firm with no readable website (a confirmed Google or Yelp listing
with 4.5 stars or more on 100 reviews or more), and read gaps: every
"Not read" Item records gap_side (firm / aisharc) and gap_reason (Spec
s.4.3 rule 2b). New audits are stamped '2.25' with 57 rows (0/7/32/18).
Below: the v2.21 description, kept as history.


Implements the scored audit (26 scored Items in 7 Categories) and the 18
Ranking Suggestions, as defined in the Audit Specification v2.21 (decided
by Tim 2026-12-12). New audits are stamped spec_version '2.21' with 51
rows: 7 Category results + 26 Items + 18 Ranking Suggestions (no Gate
rows; Spec s.13). v2.21 over v2.19: S17 Facebook pages (s.9); no point
change. v2.19 over v2.15: C1.3 retired, C1.1 and C1.2 9 points
each (s.6.1); bbb.org is not read, C3.2 is Not checked with the BBB
profile suggestion and link (s.6.3). v2.15 over v2.14: C2.1 passes on any page read
(s.6.2); a firm failing C2.1 is graded no higher than C, flag Area not
confirmed (s.8); S14-S16 (s.9).

CONTROLLED VOCABULARY (Spec s.7; enforced by the audit DB CHECK constraint):
  Item:               Pass, Pass with warning, Missing, Conflict, Not accessible
  Category result:    points earned out of points available ("13 of 22 points")
  Ranking Suggestion: Observed, Recommendation, Not checked for the seventeen
      Section 6 factors S1-S17; Complete, Suggested, Not checked for the
      Section 4 suggestion C3.2 BBB accreditation and rating consistent with
      bbb.org (Spec s.4.3 rule 8). C4.1 six-line warranty card is withdrawn
      in v2.14 (C4.6 tests warranty; its other lines are S13) and its code
      is not reused.

There is NO "Fail" and NO "Not confirmed" as an Item result. On cards a Not
accessible Item is displayed as Fail — Not confirmed, and the original score
stands (Spec s.7). "Fail" in the Spec's Item rules is recorded as Missing
(the source was read and the criteria are not met). Pass with warning
counts as Pass for the Item's points and the Grade, and is not a High
Priority issue.

GRADE (Spec s.8): A = 65+, B = 50-64, C = 30-49, D = below 30. There is NO
Grade F (retired in v2.14). Two caps force D whatever the points, with the
total still shown:
  * No readable website (Spec s.5): no website, or a website unreadable for
    a reason on the firm's side — NO-WEBSITE, CERT-INVALID, PARKED, DEAD,
    SUSPENDED, WRONG-CONTENT, and BLOCKED or JS-ONLY when the rendered read
    also fails (both methods fail, s.4.1.1). The Items that can only be
    checked on the firm's own site fail and earn 0 points; the listing-based
    Items are scored from the listings; the firm is ranked on its points
    with the flag beside its name.
  * Identity not confirmed (Spec s.6.6): the website names a different
    business from the listings — not a name variant — and no phone, street
    address or licence number ties the website to at least one listing.
A reason on AI Sharc's side (APPROVAL-EXPIRED, PROXY-REFUSED), or a read the
rendered method has not decided, leaves the audit UNVERIFIED: no grade, not
ranked, until a re-check.

This engine decides results from EVIDENCE. It does not fetch anything. The
evidence fetchers (evidence/) supply the evidence; run_audit.py assembles it.
Nothing is invented: a fact that could not be read is Not accessible (or Not
checked for a Ranking Suggestion), never estimated.
"""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

SPEC_VERSION = "2.36"
# Spec v2.35 s.8 (Tim 2026-12-21): Items with an AI Sharc-side read gap are left out of the score; the
# total is scaled to 100 over the points checked, and an audit with more than this many points
# unchecked is unverified (UNCHECKED-OVER-25).
UNCHECKED_LIMIT = 25
# Spec v2.36 s.4.3 rule 2c (Tim 2026-12-22): an Item with an AI Sharc-side gap first takes the firm's last good
# reading of it from the last 45 days (evidence["carried_over"] = {item_id: {"result", "date", "note"}}).
CARRY_OVER_DAYS = 45
CARRY_PREFIX = "Carried over from the audit of %s (not re-checked today): "
UNCHECKED_REASON = "UNCHECKED-OVER-25"

# ---------------------------------------------------------------------------
# Controlled vocabulary (Spec s.7)
# ---------------------------------------------------------------------------

PASS = "Pass"
FAIL = "Fail"   # Spec wording only; never written as an Item result
PASS_WITH_WARNING = "Pass with warning"
MISSING = "Missing"
CONFLICT = "Conflict"
NOT_ACCESSIBLE = "Not accessible"

OBSERVED = "Observed"
RECOMMENDATION = "Recommendation"
NOT_CHECKED = "Not checked"

# Section 4 Ranking Suggestion statuses (C3.2 only, Spec s.4.3 rule 8).
COMPLETE = "Complete"
SUGGESTED = "Suggested"

FAILED_ITEM_RESULTS = frozenset({MISSING, CONFLICT, NOT_ACCESSIBLE})
PASSED_ITEM_RESULTS = frozenset({PASS, PASS_WITH_WARNING})

# Grade bands on the 100-point total (Spec s.8). There is no F.
GRADE_BANDS = [(60, "A"), (45, "B"), (30, "C"), (0, "D")]   # v2.25 (65/50/30 until v2.24)
STRONG_LISTING_GRADE = "C"   # Spec v2.25 s.5
STRONG_LISTING_MIN_RATING = 4.5
STRONG_LISTING_MIN_REVIEWS = 100
CAPPED_GRADE = "D"
# Area cap (Spec v2.15 s.8): a firm whose C2.1 fails is graded no higher
# than C for that query; a D on points stays D.
AREA_CAPPED_GRADE = "C"

# Audit Data row counts (Spec s.13).
ROWS_TOTAL = 57
CATEGORY_ROWS = 7
ITEM_ROWS = 31
SUGGESTION_ROWS = 19


def grade_from_points(total: int) -> str:
    """Grade letter from the 100-point total (Spec s.8). Eligible firms only."""
    for floor, letter in GRADE_BANDS:
        if total >= floor:
            return letter
    return "D"


# Inability to Access Website Reasons (Spec s.4.1.1, s.5).
# Firm side: the firm is scored under the No readable website rule.
FIRM_SIDE_REASONS = frozenset({
    "CERT-INVALID", "PARKED", "DEAD", "SUSPENDED", "WRONG-CONTENT",
    "NO-WEBSITE",
})
# Recorded from the page read (the site answers, but with a parking page,
# a suspended-host page or another business's content): firm side even
# though the fetch returned text.
PAGE_READ_REASONS = frozenset({"PARKED", "SUSPENDED", "WRONG-CONTENT"})
# Unclear: decided by the rendered read. Firm side only when BOTH methods
# fail (s.5 "Who the flag covers").
RENDER_DECIDED_REASONS = frozenset({"BLOCKED", "JS-ONLY"})
# AI Sharc side: the audit is unverified (no grade, not ranked).
AI_SHARC_SIDE_REASONS = frozenset({"APPROVAL-EXPIRED", "PROXY-REFUSED"})
# Unclear, decided by a second network (2026-12-09): the audit server got
# no answer although the domain resolves. Unverified (no grade, re-check)
# until a read from a second network (Tim's computer) decides.
SECOND_NETWORK_REASONS = frozenset({"NO-RESPONSE"})
NO_READABLE_WEBSITE_REASONS = FIRM_SIDE_REASONS | RENDER_DECIDED_REASONS
FLAG_NO_READABLE_WEBSITE = "No readable website"
FLAG_IDENTITY_NOT_CONFIRMED = "Identity not confirmed"
FLAG_AREA_NOT_CONFIRMED = "Area not confirmed"

# Answer/search crawlers + Claude-User whose block fails C7.1 (Spec s.6.9).
M1_BLOCKING_TOKENS = (
    "OAI-SearchBot",
    "Claude-SearchBot",
    "PerplexityBot",
    "Meta-WebIndexer",
    "Applebot",
    "Claude-User",
)
M1_NON_BLOCKING_TOKENS = (
    "GPTBot",
    "ClaudeBot",
    "Google-Extended",
    "Applebot-Extended",
    "Meta-ExternalAgent",
)

# Category order (shopping-impact order, Spec s.6).
CATEGORY_ORDER = (
    "Reputation",
    "Area Coverage",
    "Credentials and Trust",
    "Pricing and Warranty",
    "Hours and Active Status",
    "Identity and Contact",
    "Machine Readability",
)

# Points allocation v5 (Spec v2.25 s.6, decided by Tim 2026-12-15): 32 Items,
# 100 points. G6.2, C6.1 and G1 carry 0 points (checked, shown as advice). From
# v2.29 (Tim 2026-12-17) C1.2 rating consistency is Ranking Suggestion S18, so
# 31 Items, still 100 points (it carried 0).
ITEM_POINTS: Dict[str, int] = {
    "C1.1": 1, "C1.4": 8,
    "C2.1": 16, "C2.2": 2, "C2.3": 2, "C2.4": 1,
    "C2.5": 2, "C2.6": 8, "C2.7": 5, "C2.8": 6,
    "C3.1": 3, "G6.1": 1, "G6.2": 0, "G6.3": 2, "C3.3": 2,
    "C4.2": 7, "C4.3": 1, "C4.4": 1, "C4.5": 5, "C4.6": 1,
    "C5.1": 2, "C5.2": 1, "C5.3": 1,
    "C6.1": 0, "C6.2": 8, "G1": 0,
    "C7.1": 1, "C7.2": 7, "C7.3": 3, "C7.4": 1, "C7.5": 2,
}
CATEGORY_POINTS: Dict[str, int] = {
    "Reputation": 9,
    "Area Coverage": 42,
    "Credentials and Trust": 8,
    "Pricing and Warranty": 15,
    "Hours and Active Status": 4,
    "Identity and Contact": 8,
    "Machine Readability": 14,
}
# Distances for C2.6, C2.7 and C2.8 (Spec v2.25 s.6.11), in miles.
NEARBY_PLACE_MILES = 25
NEARBY_PLACE_MIN = 11
NEARBY_ZIP_MILES = 10
FIRM_LOCATION_MILES = 10

# Item id -> (Category, Item label), in the Spec s.6 table order (the row
# order of Audit Data). The row's Item text is "<code> <label>".
ITEM_CATALOG: Dict[str, tuple] = {
    "C1.1": ("Reputation", "Rating and review count readable"),
    "C1.4": ("Reputation", "Review volume"),
    "C2.1": ("Area Coverage", "Service-area page naming town and ZIP"),
    "C2.2": ("Area Coverage", "Install and repair listed separately on that page"),
    "C2.3": ("Area Coverage", "Brands and system types served on that page"),
    "C2.4": ("Area Coverage", "Unique primary phone and booking route on that page"),
    "C2.5": ("Area Coverage", "Searched town named on the website"),
    "C2.6": ("Area Coverage", "11 or more places within 25 miles of the searched ZIP named on the website"),
    "C2.7": ("Area Coverage", "A ZIP within 10 miles of the searched ZIP named on the website"),
    "C2.8": ("Area Coverage", "Firm located within 10 miles of the searched ZIP"),
    "C3.1": ("Credentials and Trust", "Single consistent applicable state licence number published"),
    "G6.1": ("Credentials and Trust", "Google Business Profile matches"),
    "G6.2": ("Credentials and Trust", "Meta place matches"),
    "G6.3": ("Credentials and Trust", "Yelp listing matches"),
    "C3.3": ("Credentials and Trust", "Insurance stated on the website"),
    "C4.2": ("Pricing and Warranty", "Diagnostic fee in dollars"),
    "C4.3": ("Pricing and Warranty", "Free-estimate status for install, stated separately"),
    "C4.4": ("Pricing and Warranty", "Free-estimate status for repair, stated separately"),
    "C4.5": ("Pricing and Warranty", "Financing stated on the website"),
    "C4.6": ("Pricing and Warranty", "Warranty: parts and labour years stated"),
    "C5.1": ("Hours and Active Status", "Day-by-day hours readable"),
    "C5.2": ("Hours and Active Status", "Hours, 24-hour, weekend, and emergency status consistent across sources"),
    "C5.3": ("Hours and Active Status", "24-hour service stated"),
    "C6.1": ("Identity and Contact", "One unique primary phone number everywhere"),
    "C6.2": ("Identity and Contact", "Founding year and business lineage consistent across sources"),
    "G1": ("Identity and Contact", "Exact name"),
    "C7.1": ("Machine Readability", "AI crawler access"),
    "C7.2": ("Machine Readability", "Key facts readable without JavaScript"),
    "C7.3": ("Machine Readability", "LocalBusiness structured data"),
    "C7.4": ("Machine Readability", "Sitemap"),
    "C7.5": ("Machine Readability", "Readable website"),
}
ITEM_ORDER = tuple(ITEM_CATALOG)
# Items whose rule lives on as a Ranking Suggestion (Spec v2.29: C1.2 -> S18).
RETIRED_ITEM_CATALOG: Dict[str, tuple] = {
    "C1.2": ("Reputation", "Rating figures consistent across sources"),
}

# Spec s.5 "How it is scored": for a firm flagged No readable website these
# Items can only be checked on the firm's own site, so they fail and earn 0
# points. C3.1 is scored as usual: it fails on its own rule unless the
# licence number is readable elsewhere (a listing) and on the register.
WEBSITE_ONLY_ITEMS = frozenset({
    "C2.1", "C2.2", "C2.3", "C2.4", "C2.5", "C2.6", "C2.7", "C3.3",
    "C4.2", "C4.3", "C4.4", "C4.5", "C4.6",
    "C6.2", "C7.1", "C7.2", "C7.3", "C7.4", "C7.5",
})
# Items the listings can answer (scored from the listings as usual).
LISTING_ITEMS = frozenset({
    "C1.1", "C1.4", "G6.1", "G6.2", "G6.3",
    "C5.1", "C5.2", "C5.3", "C6.1", "G1", "C2.8",
})

# The three listing Items, by platform (Spec s.6.3).
LISTING_ITEM_PLATFORM = {"G6.1": "google", "G6.2": "meta", "G6.3": "yelp"}
PLATFORM_NAMES = {"google": "Google Business Profile", "meta": "Meta place",
                  "yelp": "Yelp"}
# The independent platforms for C1.1, C1.2 and C1.4 (Spec s.6.1).
REVIEW_PLATFORMS = ("google", "meta", "yelp")
REVIEW_VOLUME_THRESHOLD = 100   # provisional (Spec s.6.1)
# Platforms whose listing content may not be stored (Spec v2.14 s.4: for a
# Google listing the audit stores the place ID, the per-Item result, the
# Maps link and checked_at — not Google's wording or figures). The engine
# uses their figures to decide a result but never writes them into a row's
# evidence text.
REDACTED_PLATFORMS = ("google",)
GOOGLE_NOT_STORED = "Google's figures and wording are not stored (Spec v2.14 s.4)"


YELP_NOT_STORED = "Yelp's figures are not stored (Yelp API terms)"


def _redacted(platform: str, v: Optional[Dict[str, Any]] = None) -> bool:
    return platform in REDACTED_PLATFORMS or bool((v or {}).get("redacted"))


def _not_stored(platform: str) -> str:
    return YELP_NOT_STORED if platform == "yelp" else GOOGLE_NOT_STORED

# The eighteen Section 6 Ranking Suggestions (Spec s.9): id -> code.
SUGGESTION_CODES: Dict[str, str] = {
    "booking_route": "S1",
    "availability": "S2",
    "price": "S3",
    "brand_coverage": "S4",
    "dispatch": "S5",
    "llms_txt": "S6",
    "epa_608": "S7",
    "rebates": "S8",
    "bing_apple_maps": "S9",
    "repair_or_replace": "S10",
    "install_estimate_contents": "S11",
    "sales_visit_answers": "S12",
    "warranty_details": "S13",
    "location_page": "S14",
    "area_structured_data": "S15",
    "listing_service_area": "S16",
    "facebook_pages": "S17",
    "rating_consistency": "S18",
}
SUGGESTION_IDS = tuple(SUGGESTION_CODES)
LEVER_IDS = SUGGESTION_IDS  # v1.22 alias

SUGGESTION_LABELS: Dict[str, str] = {
    "booking_route": "Booking and quote route",
    "availability": "Availability",
    "price": "Price for this user",
    "brand_coverage": "Brand and system coverage",
    "dispatch": "Service-area dispatch",
    "llms_txt": "Machine discovery (llms.txt)",
    "epa_608": "EPA 608 certification stated (HVAC only)",
    "rebates": "Utility and tax rebates stated",
    "bing_apple_maps": "Bing Places and Apple Maps listings",
    "repair_or_replace": "Repair-or-replace guidance",
    "install_estimate_contents": "Installation estimate contents",
    "sales_visit_answers": "Answers to sales-visit questions",
    "warranty_details": "Warranty details beyond C4.6",
    "location_page": "Location page for the searched area",
    "area_structured_data": "Service area in structured data and llms.txt",
    "listing_service_area": "Listings show the same service area",
    "facebook_pages": "Facebook pages",
    "rating_consistency": "Ratings agree across sources",
}

# The Section 4 Ranking Suggestion (Spec s.6.3): C3.2 only from v2.14.
SECTION_4_SUGGESTION_IDS = ("C3.2",)
SECTION_4_SUGGESTIONS: Dict[str, tuple] = {
    "C3.2": ("Credentials and Trust",
             "C3.2 BBB accreditation and rating consistent with bbb.org"),
}

# S11 estimate lines per trade (Spec s.4.3 rule 8, s.9; the HVAC list is
# the Spec's, the plumbing, electrical and roofing lists were approved by
# Tim 2026-11-28 for Licensed Home Trade Field Mapping Rev 15). S11 is
# Observed when the website states, for each line of the firm's trade,
# whether an installation estimate covers it. (key, label) pairs.
S11_LINES = {
    "HVAC": (("permits", "permits"),
             ("old_unit_removal", "removal of the old unit"),
             ("thermostat", "thermostat"),
             ("ductwork", "ductwork")),
    "Plumbing": (("permits_inspection", "permits and inspection"),
                 ("old_fixture_removal", "removal and disposal of the old "
                  "fixture or water heater"),
                 ("valves_supply_fittings", "new valves, supply lines and fittings"),
                 ("wall_patching", "patching walls or access openings")),
    "Electrical": (("permits_inspection", "permits and inspection"),
                   ("utility_coordination", "utility coordination (meter pull "
                    "or reconnect)"),
                   ("breakers_wiring_materials", "breakers, wiring and materials"),
                   ("drywall_patching", "patching drywall")),
    "Roofing": (("permits", "permits"),
                ("tear_off_disposal", "tear-off and disposal of old layers"),
                ("decking_per_sheet", "decking replacement (price per sheet)"),
                ("underlayment_flashing_ventilation", "underlayment, flashing "
                 "and ventilation")),
}
S11_HVAC_LINES = tuple(k for k, _ in S11_LINES["HVAC"])
# S12 sales-visit question examples per trade (approved by Tim 2026-11-28).
# S12 is Observed when the website answers at least one of them.
S12_EXAMPLES = {
    "HVAC": ("load calculation", "ductwork inspection"),
    "Plumbing": ("water heater sizing (tank vs tankless)",
                 "camera inspection of the sewer line", "water-pressure test"),
    "Electrical": ("panel capacity and load calculation for an upgrade",
                   "code updates (GFCI/AFCI) the job will trigger",
                   "EV-charger circuit needs"),
    "Roofing": ("how many existing layers and the decking condition",
                "attic ventilation check",
                "storm-damage inspection and help with insurance claims"),
}
# S13 lines: the retired six-line card's other four lines (Spec s.6.7).
S13_LINES = ("repair_warranty", "registration", "transferable", "claim_line")

# ---------------------------------------------------------------------------
# Evidence and rows
# ---------------------------------------------------------------------------


@dataclass
class Evidence:
    """One verified fact, or a recorded failure to read it."""
    method: str
    source_url: Optional[str] = None
    date: Optional[str] = None
    exact: Optional[str] = None
    accessible: bool = True
    reason: Optional[str] = None

    def note(self) -> str:
        if not self.accessible:
            return "Not accessible: %s" % (self.reason or "source could not be read")
        parts = [p for p in (self.source_url, self.date, self.exact) if p]
        return "; ".join(parts) if parts else self.method


@dataclass
class Row:
    seq: int
    row_type: str                    # Category result | Item | Ranking Suggestion
    label: str
    result: str
    evidence: str = ""
    why: str = ""
    human_review: bool = False
    review_reason: str = ""
    category: Optional[str] = None
    item_id: Optional[str] = None
    gate_id: Optional[str] = None    # unused; kept so older row dicts still load
    lever_id: Optional[str] = None   # Section 6 suggestion id
    points: int = 0
    points_available: int = 0
    code: Optional[str] = None       # S1-S16 for Section 6 suggestions
    gap_side: Optional[str] = None   # v2.25 s.4.3 rule 2b: 'firm' | 'aisharc'
    gap_reason: Optional[str] = None

    def as_dict(self) -> Dict[str, Any]:
        return {
            "seq": self.seq,
            "row_type": self.row_type,
            "label": self.label,
            "result": self.result,
            "evidence": self.evidence,
            "why_it_matters": self.why,
            "human_review": self.human_review,
            "review_reason": self.review_reason,
            "category": self.category,
            "item_id": self.item_id,
            "gate_id": self.gate_id,
            "lever_id": self.lever_id,
            "code": self.code,
            "points": self.points,
            "points_available": self.points_available,
            "gap_side": self.gap_side,
            "gap_reason": self.gap_reason,
        }


@dataclass
class Definitions:
    gates: Dict[str, Dict[str, str]] = field(default_factory=dict)
    items: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    levers: Dict[str, Dict[str, str]] = field(default_factory=dict)

    @classmethod
    def load(cls, path: str) -> "Definitions":
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
        gates: Dict[str, Dict[str, str]] = {}
        gate_ids = ("G1", "G2", "G3", "G4", "G5", "G6")
        for gid, entry in zip(gate_ids, raw.get("gates", [])):
            gates[gid] = dict(entry)
        items = {e["id"]: dict(e) for e in raw.get("items", [])}
        levers = {e["id"]: dict(e) for e in raw.get("levers", [])}
        return cls(gates=gates, items=items, levers=levers)

    def why(self, kind: str, key: str) -> str:
        table = {"gate": self.gates, "item": self.items, "lever": self.levers}[kind]
        entry = table.get(key) or {}
        return entry.get("pass_criteria", "") or entry.get("observed_only_if", "")


# ---------------------------------------------------------------------------
# Normalisation helpers
# ---------------------------------------------------------------------------

_PHONE_DIGITS = re.compile(r"\D+")
_WS = re.compile(r"\s+")


def norm_phone(raw: Optional[str]) -> Optional[str]:
    """Normalise a phone to its last 10 digits, or None if not a phone."""
    if not raw:
        return None
    digits = _PHONE_DIGITS.sub("", raw)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) == 10 and len(set(digits)) == 1:
        return None   # Spec v2.27 s.6.6: 0000000000 is not a phone
    return digits if len(digits) == 10 else None


def norm_text(raw: Optional[str]) -> str:
    """Normalise a name for comparison (Spec s.6.6, loosened 2026-11-16):
    case, curly quotes, HTML entities, '&' vs 'and', commas and periods and
    a trailing legal suffix are ignored, and 'A/C' compares equal to 'AC'.
    A name that differs by a real word still differs."""
    import html as _html
    cleaned = (raw or "").replace("’", "'").replace("‘", "'") \
        .replace("“", '"').replace("”", '"')
    cleaned = _html.unescape(cleaned)
    cleaned = re.sub(r"(?i)\ba[./]\s*c\b", "AC", cleaned)
    cleaned = cleaned.replace("&", " and ")
    cleaned = re.sub(r"[,.;:!?()\"/]", " ", cleaned)
    cleaned = re.sub(r"\band\b", " ", cleaned, flags=re.I)
    cleaned = _WS.sub(" ", cleaned.strip()).lower()
    cleaned = re.sub(
        r"\b(llc|inc|corp|corporation|co|ltd|lp|llp)\s*$", "", cleaned).strip()
    return _WS.sub(" ", cleaned).strip()


def norm_licence(raw: Optional[str]) -> Optional[str]:
    """Strip a TDLR prefix, leading zeros, and the trailing endorsement
    letter; the register's license_number is numeric only. E.g.
    TACLB00097767E -> 97767."""
    if not raw:
        return None
    s = re.sub(r"^(TACLA|TACLB|TECL)", "", raw.strip().upper())
    m = re.search(r"\d+", s)
    if not m:
        return None
    return m.group(0).lstrip("0") or "0"


def parse_rating(raw: Optional[str]) -> Optional[float]:
    if not raw:
        return None
    m = re.search(r"(\d(?:\.\d)?)\s*(?:/|out of|of)\s*5", raw)
    if m:
        return float(m.group(1))
    m = re.search(r"(\d\.\d)", raw)
    return float(m.group(1)) if m else None


def parse_count(raw: Optional[str]) -> Optional[int]:
    if not raw:
        return None
    m = re.search(r"([\d,]+)\s*(?:reviews?|ratings?)", raw)
    return int(m.group(1).replace(",", "")) if m else None


# Words that do not make two trade names the same business on their own
# (identity-not-confirmed name-variant test, Spec s.6.6).
GENERIC_NAME_WORDS = frozenset({
    "the", "of", "a", "an", "llc", "inc", "co", "corp", "company", "ltd",
    "hvac", "ac", "air", "conditioning", "heating", "cooling", "heat",
    "refrigeration", "mechanical", "plumbing", "plumber", "plumbers",
    "electric", "electrical", "electrician", "electricians", "roofing",
    "roofers", "roof", "services", "service", "solutions", "systems",
    "contractors", "contractor", "contracting", "home", "comfort", "pros",
    "pro", "experts", "expert", "repair", "repairs", "installation",
    "texas", "tx", "and", "&", "group", "enterprises", "llp", "lp",
})


def names_are_variants(a: Optional[str], b: Optional[str]) -> bool:
    """True when two business names are the same name or a name variant:
    equal after s.6.6 normalisation, one contains the other, or they share
    a distinctive word (one that is not a generic trade word). A name
    variant is the same business for identity purposes; it may still fail
    G1 under the normal rules (Spec s.6.6)."""
    na, nb = norm_text(a), norm_text(b)
    if not na or not nb:
        return False
    if na == nb or na in nb or nb in na:
        return True
    wa = {w for w in na.split() if len(w) >= 3 and w not in GENERIC_NAME_WORDS}
    wb = {w for w in nb.split() if len(w) >= 3 and w not in GENERIC_NAME_WORDS}
    return bool(wa & wb)


# ---------------------------------------------------------------------------
# Scored Items (Pass / Pass with warning / Missing / Conflict / Not accessible)
# ---------------------------------------------------------------------------


# Spec v2.17 §4.3 rule 2 (Tim, 2026-12-03): "always use Missing instead of Not accessible" until the
# audits are shown to receive all the data accurately and repeatably. An Item the audit could not read
# is recorded as Missing; its evidence note starts with NOT_READ_PREFIX so a true access gap can still
# be told apart from a fact the firm does not publish (the 'Legitimate C/D?' check on the rankings sheet).
# Points do not change: Missing and Not accessible both earn 0.
# AISHARC_NOT_ACCESSIBLE_AS_MISSING=0 turns the relabelling off; the rule tests and the dummy/Airtron
# validation set it, because they test the underlying Item logic, which still decides Not accessible.
NOT_READ_PREFIX = "Not read (recorded as Missing, Spec v2.17): "


def not_accessible_recorded_as_missing() -> bool:
    return os.environ.get("AISHARC_NOT_ACCESSIBLE_AS_MISSING", "1") != "0"


def _item(item_id: str, result: str, evidence: str, defs: Definitions,
          human_review: bool = False, review_reason: str = "") -> Row:
    if result == NOT_ACCESSIBLE and not_accessible_recorded_as_missing():
        result, evidence = MISSING, NOT_READ_PREFIX + evidence
    category, label = ITEM_CATALOG.get(item_id) or RETIRED_ITEM_CATALOG[item_id]
    available = ITEM_POINTS.get(item_id, 0)
    earned = available if result in PASSED_ITEM_RESULTS else 0
    return Row(0, "Item", label, result, evidence, defs.why("item", item_id),
               human_review=human_review, review_reason=review_reason,
               category=category, item_id=item_id,
               points=earned, points_available=available)


def check_g1_exact_name(ev: Dict[str, Any], defs: Definitions) -> Row:
    """G1 exact name — 5 points (Spec s.6.6). Fail if the name differs on
    any checked source and no mapping page explains it."""
    names: Dict[str, str] = {}
    for src, val in (ev.get("names") or {}).items():
        if val:
            names[src] = val
    readable = len(names)
    distinct = {norm_text(v) for v in names.values()}
    # The reference name a redacted platform's name is compared with: the
    # website's, else the first other source's.
    shown = {s: v for s, v in names.items() if not _redacted(s)}
    ref = names.get("website") or (shown[sorted(shown)[0]] if shown else None)

    def desc():
        parts = []
        for s, v in sorted(names.items()):
            if _redacted(s):
                same = ref is not None and norm_text(v) == norm_text(ref)
                parts.append("%s: name %s (%s)" % (
                    s, "matches %s" % ("the website" if names.get("website") else "the other sources")
                    if same else "differs", GOOGLE_NOT_STORED))
            else:
                parts.append("%s: %s" % (s, v))
        return "; ".join(parts)
    if readable < 2:
        return _item("G1", NOT_ACCESSIBLE,
                     "Only %d source(s) readable for the name (%s) — cannot verify "
                     "the name across website and listings."
                     % (readable, ", ".join(sorted(names)) or "none"),
                     defs, human_review=True,
                     review_reason="Name could not be verified across sources; "
                     "access problem, not a found difference.")
    if len(distinct) == 1:
        return _item("G1", PASS,
                     "Name identical on %d checked sources: %s"
                     % (readable, desc()),
                     defs)
    if ev.get("mapping_page"):
        return _item("G1", PASS,
                     "Name differs across sources but an old-to-new mapping page "
                     "explains it: %s" % ev["mapping_page"],
                     defs)
    return _item("G1", MISSING,
                 "Name differs on checked sources: %s" % desc(),
                 defs)


def check_listing_item(item_id: str, ev: Dict[str, Any],
                       defs: Definitions) -> Row:
    """G6.1 Google Business Profile matches, G6.2 Meta place matches, G6.3
    Yelp listing matches — 1 point each (Spec s.6.3, s.4.3 rules 2 and 7).

    Evidence (per platform): status "found" | "absent" | "not_checked";
    search (the search set used); reason (why not checked); listing
    {name, phone, url, categories}; name_match, phone_match, category_match
    (True / False / None when it could not be read); service_area_shown and
    service_area_match (Meta and Yelp only — Google gives no service area,
    so G6.1 never tests it); mismatch (text).

      not_checked -> Not accessible (shown as Not confirmed, 0 points)
      absent      -> Missing (searched, no listing on that platform)
      found, a criterion False -> Missing
      found, a criterion unreadable -> Not accessible
      found, all criteria met -> Pass
    """
    platform = LISTING_ITEM_PLATFORM[item_id]
    pname = PLATFORM_NAMES[platform]
    status = (ev or {}).get("status") or "not_checked"
    if status == "not_checked":
        searched = (" Searched: %s." % ev["search"]) if ev.get("search") else ""
        return _item(item_id, NOT_ACCESSIBLE,
                     "%s could not be checked: %s. The listing could not be "
                     "checked; this is not a finding that it is missing.%s"
                     % (pname, ev.get("reason") or "no read of this platform "
                        "in this audit", searched), defs)
    if status == "absent":
        if item_id == "G6.1" and "NO-GOOGLE-MATCH" in (ev.get("reason") or ""):
            # Spec v2.27 s.13 rule 3: nothing settled after every search.
            row = _item(item_id, MISSING,
                        "No Google listing matches your business name, phone and address "
                        "after the search set (%s). Make your Google listing show the same "
                        "name, phone and address as your website."
                        % (ev.get("search") or "platform search"), defs)
            row.gap_side, row.gap_reason = GAP_FIRM, "NO-GOOGLE-MATCH"
            return row
        if item_id == "G6.2":
            # Spec v2.25 s.4.3 rule 2b: looked up and no Meta place found is
            # firm side (v2.22 s.13: "no Meta place found").
            row = _item(item_id, MISSING,
                        "No Meta place found for your business (%s). Set up your Facebook "
                        "Page as a local business with the same name, phone and address as "
                        "your website." % (ev.get("search") or "Meta place lookup"), defs)
            row.gap_side, row.gap_reason = GAP_FIRM, "NO-META-PLACE"
            return row
        return _item(item_id, MISSING,
                     "No %s listing found for the firm after the search set (%s)."
                     % (pname, ev.get("search") or "platform search"), defs)
    listing = ev.get("listing") or {}
    ref = listing.get("url") or listing.get("place_id") or ""
    criteria = [("name", ev.get("name_match")),
                ("phone", ev.get("phone_match")),
                ("Primary Business Category", ev.get("category_match"))]
    if platform != "google" and ev.get("service_area_shown"):
        criteria.append(("service area", ev.get("service_area_match")))
    failed = [c for c, ok in criteria if ok is False]
    unknown = [c for c, ok in criteria if ok is None]
    if _redacted(platform):
        found_text = "%s listing, place ID %s (%s; checked_at %s; %s)" % (
            pname, listing.get("place_id") or "not recorded",
            listing.get("url") or "no link recorded",
            listing.get("checked_at") or "not recorded", GOOGLE_NOT_STORED)
    else:
        found_text = "%s listing %s (%s)" % (pname, listing.get("name") or "",
                                             ref or "no link recorded")
    if failed == ["phone"] and item_id == "G6.1" and ev.get("website_match"):
        # Spec v2.21 s.6.3 (Tim, 2026-12-12): the listing's name, category and
        # website match and only the phone differs (often a tracking or
        # second line): Pass with warning; C6.1 still counts the extra number.
        return _item(item_id, PASS_WITH_WARNING,
                     "%s matches the website's name, website and a Primary Business "
                     "Category that fits the trade, but its phone is not one of the "
                     "website's numbers%s. Use the same number on the listing and the "
                     "website." % (found_text, (" — %s" % ev["mismatch"])
                                   if ev.get("mismatch") else ""), defs)
    dup_note = ""
    if item_id == "G6.3" and ev.get("duplicates"):
        # Spec v2.26 s.4 rule 3 (iii): duplicate listings, no points.
        dup_note = (" Yelp shows %d listings for your business; ask Yelp to merge them "
                    "(other listings: %s)." % (len(ev["duplicates"]) + 1,
                                               ", ".join(ev["duplicates"])))
    elif item_id == "G6.1" and ev.get("duplicates"):
        # Spec v2.27 s.13 rule 1: duplicate Google listings, no points.
        dup_note = (" Google shows %d listings for your business; ask Google to merge or "
                    "remove the extra ones (other listings: %s)."
                    % (len(ev["duplicates"]) + 1, ", ".join(ev["duplicates"])))
    if failed:
        row = _item(item_id, MISSING,
                    "%s found but does not match on: %s%s.%s"
                    % (found_text, ", ".join(failed),
                       (" — %s" % ev["mismatch"]) if ev.get("mismatch") else "",
                       dup_note), defs)
        if ev.get("website_no_phone") and "phone" in failed:
            # Spec v2.27 s.4.3 rule 2b: the readable website shows no phone.
            row.evidence += (" Your website shows no phone number an AI shopping agent can "
                             "read: show your main phone number as text on every page, and "
                             "in your structured data.")
            row.gap_side, row.gap_reason = GAP_FIRM, "WEBSITE-NO-PHONE"
        elif ev.get("website_no_name") and "name" in failed:
            row.evidence += (" Your website shows no business name an AI shopping agent can "
                             "read: show your business name as text on every page, and in "
                             "your structured data.")
            row.gap_side, row.gap_reason = GAP_FIRM, "WEBSITE-NO-NAME"
        elif item_id == "G6.3" and ev.get("phone_differs") and "phone" in failed:
            # Spec v2.26: found by name and address, another phone -> firm side.
            row.evidence += (" Your Yelp listing shows a different phone from your "
                             "website: use the same phone on Yelp as on your website.")
            row.gap_side, row.gap_reason = GAP_FIRM, "YELP-PHONE-DIFFERS"
        elif item_id == "G6.1" and ev.get("phone_differs") and "phone" in failed:
            # Spec v2.27 s.13 rule 2: found by name and address, phone and website differ.
            row.evidence += (" Your Google listing shows a different phone and website from "
                             "your website: use the same phone and website on the listing as "
                             "on your website.")
            row.gap_side, row.gap_reason = GAP_FIRM, "GOOGLE-PHONE-DIFFERS"
        return row
    if unknown:
        return _item(item_id, NOT_ACCESSIBLE,
                     "%s found but %s could not be read, so the match cannot be "
                     "confirmed." % (found_text, ", ".join(unknown)), defs,
                     human_review=True,
                     review_reason="Listing found; a match criterion was not readable.")
    return _item(item_id, PASS,
                 "%s matches the website's name, the unique primary phone and a "
                 "Primary Business Category that fits the trade%s.%s"
                 % (found_text,
                    "" if platform == "google" else
                    (", and the service area shown" if ev.get("service_area_shown")
                     else "; no service area shown on the listing"), dup_note),
                 defs)


def check_g61_google(ev, defs):
    return check_listing_item("G6.1", ev, defs)


def check_g62_meta(ev, defs):
    return check_listing_item("G6.2", ev, defs)


def check_g63_yelp(ev, defs):
    return check_listing_item("G6.3", ev, defs)


def _platform_desc(src: str, v: Dict[str, Any]) -> str:
    if _redacted(src, v):
        return "%s: rating and review count read through the Places API (%s; %s)" % (
            src, v.get("url") or "no link recorded", _not_stored(src))
    return "%s: %s on %s" % (src, v.get("rating"), v.get("count"))


def _count_desc(src: str, v: Dict[str, Any]) -> str:
    if _redacted(src, v):
        return "%s: %s %d reviews (%s)" % (
            src, "at least" if (v.get("count") or 0) >= REVIEW_VOLUME_THRESHOLD
            else "fewer than", REVIEW_VOLUME_THRESHOLD, _not_stored(src))
    return "%s: %s reviews" % (src, v.get("count"))


def check_c11_rating_readable(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C1.1 rating and review count readable — 7 points (Spec s.6.1).
    A rating and review count readable on an independent platform. A review
    count of 0 is not a readable rating: Missing, citing the listing.
    Pass with warning: one platform only, the others Not accessible.
    Missing: own-site claim only, or no rating on any readable platform.
    Not accessible: no independent platform could be read."""
    platforms = ev.get("rating_platforms") or {}
    read = {s: v for s, v in platforms.items() if v.get("accessible")}
    if not read:
        return _item("C1.1", NOT_ACCESSIBLE,
                     "No independent rating platform could be read.",
                     defs, human_review=True,
                     review_reason="No rating platform readable.")
    qualifying = {s: v for s, v in read.items()
                  if v.get("rating") is not None and v.get("count") is not None
                  and v.get("count") >= 1}
    zero = {s: v for s, v in read.items() if v.get("count") == 0}
    if qualifying:
        not_read = [s for s in platforms if s not in read]
        if len(qualifying) == 1 and not_read:
            src, v = next(iter(qualifying.items()))
            return _item("C1.1", PASS_WITH_WARNING,
                         "Rating read on %s only (%s); other platforms Not "
                         "accessible in this audit (%s)."
                         % (src, _platform_desc(src, v), ", ".join(sorted(not_read))),
                         defs)
        desc = "; ".join(_platform_desc(s, v) for s, v in sorted(qualifying.items()))
        return _item("C1.1", PASS, "Rating and review count readable: %s." % desc,
                     defs)
    if zero:
        return _item("C1.1", MISSING,
                     "Listing shows 0 reviews (%s); a review count of 0 is not "
                     "a readable rating (Spec v2.14 s.6.1)."
                     % "; ".join("%s%s" % (_platform_desc(s, v),
                                           (" " + v["url"]) if v.get("url") else "")
                                 for s, v in sorted(zero.items())), defs)
    own_site = ev.get("own_site_rating")
    if own_site:
        return _item("C1.1", MISSING,
                     "Headline rating is an own-site claim only (%s), not "
                     "independently corroborated on a readable platform."
                     % own_site, defs)
    return _item("C1.1", MISSING,
                 "No rating or review count found on any readable platform.",
                 defs)


def check_c12_rating_figures(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C1.2 rating figures consistent across sources — S18 from v2.29 (Spec
    s.6.1). Needs at least two readable figures (website + one platform,
    or two platforms); a figure with 0 reviews does not count. Fewer than
    two: Not accessible. Website figure contradicting a platform: Missing.
    Same platform quoted differently: Conflict. Cross-platform differences
    only: Pass with warning (not averaged)."""
    if ev.get("same_platform_conflict"):
        return _item("C1.2", CONFLICT,
                     "Same platform quoted differently: %s"
                     % ev["same_platform_conflict"], defs,
                     human_review=True,
                     review_reason="Conflict (s.4.3) — needs a human decision.")
    website = ev.get("website_rating")
    if website and (website.get("rating") is None or website.get("count") == 0):
        website = None
    profiles = ev.get("rating_platforms") or {}
    read = {s: v for s, v in profiles.items()
            if v.get("accessible") and v.get("rating") is not None
            and v.get("count") != 0}
    n_figures = len(read) + (1 if website else 0)
    if n_figures < 2:
        figures = ([("website: %s" % website.get("rating"))] if website else []) \
            + [_platform_desc(s, v) for s, v in sorted(read.items())]
        return _item("C1.2", NOT_ACCESSIBLE,
                     "Fewer than two rating figures readable (%s); one figure "
                     "shows nothing about consistency (Spec v2.14 s.6.1)."
                     % ("; ".join(figures) or "none"), defs)
    if website:
        for src, v in sorted(read.items()):
            wr, pr = website.get("rating"), v.get("rating")
            if wr != pr:
                shows = ("a different rating (read through the Places API, "
                         "%s; %s)" % (v.get("url") or "no link recorded",
                                      _not_stored(src))
                         if _redacted(src, v) else
                         "%s on %s reviews" % (pr, v.get("count")))
                return _item("C1.2", MISSING,
                             "Website claims a customer review rating of %s, "
                             "while the %s profile shows %s. "
                             "The figures conflict, so a Shopping Agent cannot "
                             "tell which is current."
                             % (wr, src, shows), defs)
    ratings = {v.get("rating") for v in read.values()}
    if len(ratings) > 1:
        return _item("C1.2", PASS_WITH_WARNING,
                     "Ratings differ by platform, as expected; figures are "
                     "reported per platform, not averaged: %s."
                     % "; ".join(_platform_desc(s, v) for s, v in sorted(read.items())),
                     defs)
    return _item("C1.2", PASS,
                 "%d rating figures readable and consistent%s."
                 % (n_figures, (" (website %s)" % website.get("rating")) if website else ""),
                 defs)


def check_c14_review_volume(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C1.4 review volume — 4 points (new in v2.14, Spec s.6.1). At least
    100 reviews on ONE independent platform (Google, Meta or Yelp) whose
    listing has the firm's name and phone. Counts are never added across
    platforms. Missing when every readable platform shows fewer than 100;
    Not accessible when no platform can be read.

    Evidence: review_platforms (or rating_platforms) {platform: {accessible,
    count, identity_match (True / False / None), url}}."""
    platforms = ev.get("review_platforms") or ev.get("rating_platforms") or {}
    platforms = {s: v for s, v in platforms.items() if s in REVIEW_PLATFORMS}
    read = {s: v for s, v in platforms.items()
            if v.get("accessible") and v.get("count") is not None}
    if not read:
        return _item("C1.4", NOT_ACCESSIBLE,
                     "No review count readable on Google, Meta or Yelp.", defs)
    big = {s: v for s, v in read.items()
           if v.get("count") >= REVIEW_VOLUME_THRESHOLD}
    qualifying = {s: v for s, v in big.items() if v.get("identity_match") is True}
    desc = "; ".join(_count_desc(s, v) for s, v in sorted(read.items()))
    if qualifying:
        src, v = sorted(qualifying.items(), key=lambda kv: -kv[1]["count"])[0]
        return _item("C1.4", PASS,
                     "%s reviews on %s, whose listing has the firm's name and "
                     "phone (counts per platform, not added: %s)."
                     % ("At least %d" % REVIEW_VOLUME_THRESHOLD if _redacted(src, v)
                        else v["count"], src, desc), defs)
    unconfirmed = {s: v for s, v in big.items() if v.get("identity_match") is None}
    if unconfirmed:
        return _item("C1.4", NOT_ACCESSIBLE,
                     "%s shows %d or more reviews, but the listing's name and "
                     "phone could not be confirmed as the firm's (%s)."
                     % (", ".join(sorted(unconfirmed)), REVIEW_VOLUME_THRESHOLD, desc),
                     defs, human_review=True,
                     review_reason="Review volume met on a listing whose name "
                     "and phone could not be confirmed.")
    if big:
        return _item("C1.4", MISSING,
                     "The only listing(s) with %d or more reviews (%s) do not "
                     "match the firm's name and phone; counts per platform: %s."
                     % (REVIEW_VOLUME_THRESHOLD, ", ".join(sorted(big)), desc), defs)
    return _item("C1.4", MISSING,
                 "Every readable platform shows fewer than %d reviews (counts "
                 "per platform, not added: %s)." % (REVIEW_VOLUME_THRESHOLD, desc),
                 defs)


def _page_item(item_id: str, page: Dict[str, Any], field: str,
               present_text: str, absent_text: str, defs: Definitions) -> Row:
    if not page.get("accessible", True):
        return _item(item_id, NOT_ACCESSIBLE,
                     "Service-area page could not be read: %s"
                     % page.get("reason", ""), defs)
    if page.get(field):
        return _item(item_id, PASS, present_text, defs)
    return _item(item_id, MISSING, absent_text, defs)


def check_c21_area_page(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C2.1 service-area page naming town and ZIP — 7 points. From Spec
    v2.15 s.6.2 the town and ZIP may be named on the service-area page or on
    any other page of the firm's website that the audit reads; the evidence
    URL is the page where they were found (ev["found_url"])."""
    page = ev.get("service_area_page") or {}
    town, zip_ = ev.get("town", ""), ev.get("zip", "")
    if not page.get("accessible", True):
        return _item("C2.1", NOT_ACCESSIBLE,
                     "Service-area page could not be read: %s"
                     % page.get("reason", ""), defs)
    if page.get("names_town_zip"):
        return _item("C2.1", PASS, "Service-area page names %s, TX %s." % (town, zip_), defs)
    if ev.get("found_url"):
        row = _item("C2.1", PASS,
                    "%s, TX %s named on %s (not on the service-area page; any page "
                    "read counts, Spec v2.15 s.6.2)." % (town, zip_, ev["found_url"]), defs)
        row.source_url = ev["found_url"]
        return row
    pages = ev.get("pages_read") or []
    return _item("C2.1", MISSING,
                 "%s, TX %s is not named on the service-area page or on any other "
                 "page read (%d page%s)." % (town, zip_, len(pages) or 1,
                                             "" if len(pages) == 1 else "s"), defs)


def check_c22_install_repair(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C2.2 install and repair listed separately on that page — 5 points
    (service-page only, decided 2026-11-16)."""
    page = ev.get("service_area_page") or {}
    return _page_item("C2.2", page, "install_repair_separate",
                      "Install and repair listed separately on the service-area page.",
                      "Install and repair not listed separately on the service-area page.",
                      defs)


def check_c23_brands(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C2.3 brands and system types served on that page — 4 points."""
    page = ev.get("service_area_page") or {}
    return _page_item("C2.3", page, "brands_listed",
                      "Brands and system types served are listed on the service-area page.",
                      "Brands and system types served are not listed on the service-area page.",
                      defs)


def check_c24_phone_booking(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C2.4 unique primary phone and booking route on that page — 3 points."""
    page = ev.get("service_area_page") or {}
    return _page_item("C2.4", page, "phone_and_booking",
                      "Unique primary phone and booking route on the service-area page.",
                      "Unique primary phone and booking route not both on the service-area page.",
                      defs)


def check_c31_licence(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C3.1 single consistent applicable state licence number published —
    7 points. Insurance is not C3.1 evidence for roofing from v2.14 (it is
    C3.3); the plumbing certificate of insurance stays part of C3.1."""
    lic = ev.get("licence") or {}
    if not lic.get("published"):
        return _item("C3.1", MISSING,
                     "No applicable state licence number published on the "
                     "website or listings.", defs)
    reg = lic.get("register") or {}
    if not reg.get("accessible", True):
        # Spec v2.33 amendment (Tim 2026-12-20): AI Sharc's inability to read a reference
        # register never lowers a firm's grade. With no previous reading of the same licence
        # in the last 45 days, the published licence is recorded as not verified, not deducted.
        return _item("C3.1", PASS_WITH_WARNING,
                     "Licence %s published; the register could not be read (%s) and there is no "
                     "reading from the last 45 days, so it is not verified and not deducted."
                     % (lic.get("number", ""), reg.get("reason", "")), defs)
    if reg.get("previous_reading"):
        prev = reg["previous_reading"]
        if reg.get("active"):
            return _item("C3.1", PASS,
                         "Licence %s active in the register at its last reading on %s (register "
                         "unavailable on this audit: %s)." % (lic.get("number", ""), prev,
                                                             reg.get("reason", "")), defs)
        return _item("C3.1", MISSING,
                     "Licence %s not shown active in the register at its last reading on %s "
                     "(register unavailable on this audit: %s)." % (lic.get("number", ""), prev,
                                                                   reg.get("reason", "")), defs)
    if not reg.get("active"):
        return _item("C3.1", MISSING,
                     "Licence %s published but the register does not show it "
                     "active: %s" % (lic.get("number", ""), reg.get("note", "")),
                     defs)
    if lic.get("coi_expiry_unpublished") and ev.get("trade") == "Plumbing":
        return _item("C3.1", PASS_WITH_WARNING,
                     "Licence %s Current in the register; COI expiry unpublished."
                     % lic.get("number", ""), defs)
    return _item("C3.1", PASS,
                 "Licence %s published and active in the register."
                 % lic.get("number", ""), defs)


def _statement_item(item_id: str, ev: Dict[str, Any], what: str,
                    defs: Definitions) -> Row:
    """Shared shape for the v2.14 website-statement Items C3.3 and C4.5
    (Spec s.4.3 rule 2: Fail when the pages read hold no such statement).
    Evidence: accessible, statement (exact wording), url, pages_read. No
    evidence at all is Not accessible (s.4.3 rule 2: no source, no Fail)."""
    if not ev.get("accessible", False):
        return _item(item_id, NOT_ACCESSIBLE,
                     "Website pages could not be read for %s: %s"
                     % (what, ev.get("reason", "")), defs)
    if ev.get("statement"):
        return _item(item_id, PASS,
                     "Website states %s: \"%s\"%s."
                     % (what, ev["statement"],
                        (" (%s)" % ev["url"]) if ev.get("url") else ""), defs)
    return _item(item_id, MISSING,
                 "No statement of %s on the pages read (%s)."
                 % (what, ", ".join(ev.get("pages_read") or []) or "website"),
                 defs)


def check_c33_insurance(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C3.3 insurance stated on the website — 2 points (new in v2.14).
    Recorded, not verified: there is no public register."""
    return _statement_item("C3.3", ev, "that the firm is insured", defs)


def check_c42_diagnostic_fee(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C4.2 diagnostic fee in dollars — 6 points (v2.13 pass rule kept)."""
    fee = ev.get("diagnostic_fee") or {}
    if not fee.get("accessible", True):
        return _item("C4.2", NOT_ACCESSIBLE,
                     "Diagnostic fee page could not be read: %s"
                     % fee.get("reason", ""), defs)
    if fee.get("amount") is not None:
        return _item("C4.2", PASS,
                     "Diagnostic fee in dollars: %s." % fee.get("text", ""), defs)
    if fee.get("mentioned"):
        return _item("C4.2", MISSING,
                     "Diagnostic fee mentioned but no dollar figure given: %s"
                     % fee.get("text", ""), defs)
    return _item("C4.2", MISSING,
                 "Diagnostic/service-call fee amount not published.", defs)


def check_c43_free_estimate_install(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C4.3 free-estimate status for install, stated separately — 3 points."""
    st = ev.get("free_estimate_install") or {}
    if not st.get("accessible", True):
        return _item("C4.3", NOT_ACCESSIBLE,
                     "Free-estimate status for install could not be read: %s"
                     % st.get("reason", ""), defs)
    if st.get("stated"):
        return _item("C4.3", PASS,
                     "Free-estimate status for install stated: %s."
                     % st.get("text", ""), defs)
    return _item("C4.3", MISSING,
                 "Free-estimate status for install not stated.", defs)


def check_c44_free_estimate_repair(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C4.4 free-estimate status for repair, stated separately — 3 points."""
    st = ev.get("free_estimate_repair") or {}
    if not st.get("accessible", True):
        return _item("C4.4", NOT_ACCESSIBLE,
                     "Free-estimate status for repair could not be read: %s"
                     % st.get("reason", ""), defs)
    if st.get("stated"):
        return _item("C4.4", PASS,
                     "Free-estimate status for repair stated: %s."
                     % st.get("text", ""), defs)
    return _item("C4.4", MISSING,
                 "Free-estimate status for repair not stated.", defs)


def check_c45_financing(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C4.5 financing stated on the website — 2 points (new in v2.14).
    Rebates do not count (they are S8)."""
    return _statement_item("C4.5", ev, "that financing or payment plans are offered",
                           defs)


def check_c46_warranty_years(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C4.6 warranty: parts and labour years stated — 2 points (new in
    v2.14, Spec s.6.4). Pass: a parts (or manufacturer equipment) warranty
    with a number of years AND a labour warranty with a number of years.
    Fail (Missing): no warranty stated, a warranty with no years, or only
    one of parts and labour.

    Evidence: accessible, warranty_mentioned, parts_years, labour_years,
    parts_text, labour_text, url, pages_read. No evidence at all is Not
    accessible."""
    if not ev.get("accessible", False):
        return _item("C4.6", NOT_ACCESSIBLE,
                     "Website pages could not be read for the warranty: %s"
                     % ev.get("reason", ""), defs)
    parts, labour = ev.get("parts_years"), ev.get("labour_years")
    where = " (%s)" % ev["url"] if ev.get("url") else ""
    if parts and labour:
        return _item("C4.6", PASS,
                     "Parts warranty %s years (\"%s\") and labour warranty %s "
                     "years (\"%s\")%s."
                     % (parts, ev.get("parts_text") or "", labour,
                        ev.get("labour_text") or "", where), defs)
    if parts or labour:
        have, lack = ("parts", "labour") if parts else ("labour", "parts")
        return _item("C4.6", MISSING,
                     "Only the %s warranty is stated with years (%s years: \"%s\"); "
                     "no %s warranty with a number of years%s."
                     % (have, parts or labour,
                        ev.get("parts_text" if parts else "labour_text") or "",
                        lack, where), defs)
    if ev.get("warranty_mentioned"):
        return _item("C4.6", MISSING,
                     "A warranty is mentioned but no parts or labour warranty "
                     "is stated with a number of years%s." % where, defs)
    return _item("C4.6", MISSING,
                 "No warranty stated on the pages read (%s)."
                 % (", ".join(ev.get("pages_read") or []) or "website"), defs)


def check_c51_hours_readable(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C5.1 day-by-day hours readable — 5 points. Pass on day-by-day hours
    OR a verifiable 24-hour / 7-day claim."""
    h = ev.get("hours") or {}
    if not h.get("accessible", True):
        return _item("C5.1", NOT_ACCESSIBLE,
                     "Hours could not be read: %s" % h.get("reason", ""), defs)
    if h.get("day_by_day"):
        return _item("C5.1", PASS,
                     "Day-by-day hours readable: %s." % h.get("text", ""), defs)
    if h.get("emergency_claim_verified"):
        return _item("C5.1", PASS,
                     "Verifiable 24-hour / emergency claim: %s."
                     % h.get("emergency_claim", h.get("text", "")), defs)
    if h.get("partial"):
        return _item("C5.1", MISSING,
                     "Hours published but not day-by-day: %s."
                     % h.get("text", ""), defs)
    return _item("C5.1", MISSING,
                 "Day-by-day hours not published.", defs)


def check_c52_hours_consistent(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C5.2 hours, 24-hour, weekend, and emergency status consistent across
    sources — 2 points (baseline, no tightening)."""
    h = ev.get("hours_consistency") or {}
    if not h.get("accessible", True):
        return _item("C5.2", NOT_ACCESSIBLE,
                     "Hours could not be compared across sources: %s"
                     % h.get("reason", ""), defs)
    if h.get("conflict"):
        return _item("C5.2", MISSING,
                     "Hours, 24-hour, weekend, or emergency status differs "
                     "across sources: %s" % h["conflict"], defs)
    if h.get("verified_24h_claim"):
        return _item("C5.2", PASS_WITH_WARNING,
                     "Hours as stated, plus a verifiable 24-hour/emergency "
                     "claim: %s" % h["verified_24h_claim"], defs)
    return _item("C5.2", PASS,
                 "Hours, 24-hour, weekend, and emergency status consistent "
                 "across sources.", defs)


def check_c61_phone(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C6.1 one unique primary phone number everywhere — 3 points."""
    phones = {norm_phone(p) for p in (ev.get("phones") or [])}
    phones.discard(None)
    # Phones read on a redacted platform (Google): used to decide, never
    # written. {platform: phone}.
    hidden = {s: norm_phone(p) for s, p in (ev.get("redacted_phones") or {}).items()}
    hidden = {s: p for s, p in hidden.items() if p}
    extra = sorted(s for s, p in hidden.items() if p not in phones)
    if not phones and not hidden:
        return _item("C6.1", NOT_ACCESSIBLE,
                     "No phone number readable on any checked source.", defs)
    hidden_note = "".join(
        "; %s listing phone %s (%s)" % (s, "is the same number" if p in phones
                                        else "is a different number", GOOGLE_NOT_STORED)
        for s, p in sorted(hidden.items()))
    if phones:
        distinct = len(phones) + len({hidden[s] for s in extra})
    else:
        distinct = len(set(hidden.values()))
    if distinct > 1:
        return _item("C6.1", MISSING,
                     "More than one distinct phone number: %s%s."
                     % (", ".join(sorted(phones)) or "none on the other sources",
                        hidden_note), defs)
    if not phones:
        return _item("C6.1", PASS,
                     "One unique primary phone number, read on %s only%s."
                     % (", ".join(sorted(hidden)), hidden_note), defs)
    return _item("C6.1", PASS,
                 "One unique primary phone number everywhere: %s%s."
                 % (next(iter(phones)), hidden_note), defs)


def check_c62_founding_year(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C6.2 founding year and business lineage consistent — 3 points
    (v2.13 pass rule kept)."""
    years = ev.get("founding_years") or {}
    if not years:
        return _item("C6.2", MISSING,
                     "No founding year published on any readable source.", defs)
    distinct = set(years.values())
    if len(distinct) == 1:
        if len(years) == 1:
            src, yr = next(iter(years.items()))
            return _item("C6.2", PASS_WITH_WARNING,
                         "Founding year stated on %s only; other sources silent (%s)."
                         % (src, yr), defs)
        return _item("C6.2", PASS,
                     "Founding year consistent across sources: %s."
                     % next(iter(distinct)), defs)
    if ev.get("lineage_explained"):
        return _item("C6.2", PASS,
                     "Founding years differ (%s) but the lineage is explained: %s"
                     % (years, ev["lineage_explained"]), defs)
    return _item("C6.2", MISSING,
                 "Founding year differs across sources (%s) with no lineage "
                 "explaining it." % years, defs)


def check_c71_m1(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C7.1 AI crawler access (M1) — 3 points."""
    robots = ev.get("robots_txt") or {}
    if not robots.get("accessible", True):
        return _item("C7.1", NOT_ACCESSIBLE,
                     "robots.txt could not be read: %s"
                     % robots.get("reason", ""), defs)
    if not robots.get("exists", True):
        return _item("C7.1", PASS,
                     "No robots.txt — nothing blocks the answer/search crawlers.",
                     defs)
    blocked = [t for t in (robots.get("blocked_tokens") or [])
               if t in M1_BLOCKING_TOKENS]
    if blocked:
        return _item("C7.1", MISSING,
                     "robots.txt blocks: %s." % ", ".join(blocked), defs)
    only_non_blocking = [t for t in (robots.get("blocked_tokens") or [])
                         if t in M1_NON_BLOCKING_TOKENS]
    if only_non_blocking:
        return _item("C7.1", PASS,
                     "robots.txt blocks only training-only / non-answer tokens "
                     "(%s); the answer/search crawlers are not blocked."
                     % ", ".join(only_non_blocking), defs)
    return _item("C7.1", PASS,
                 "robots.txt does not block the answer/search crawlers or "
                 "Claude-User.", defs)


def check_c72_m2(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C7.2 key facts readable without JavaScript (M2) — 3 points."""
    html = ev.get("initial_html") or {}
    if not html.get("accessible", True):
        return _item("C7.2", NOT_ACCESSIBLE,
                     "Initial HTML could not be read: %s"
                     % html.get("reason", ""), defs)
    missing = html.get("missing_facts") or []
    if missing:
        return _item("C7.2", MISSING,
                     "Key facts not in the initial HTML (require JavaScript): %s."
                     % ", ".join(missing), defs)
    return _item("C7.2", PASS,
                 "Key facts readable in the initial HTML without JavaScript.",
                 defs)


def check_c73_m4(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C7.3 LocalBusiness structured data (M4) — 5 points. The trade's
    schema.org subtype (HVACBusiness, Plumber, Electrician,
    RoofingContractor) counts as LocalBusiness (Spec v2.14 s.6.9)."""
    ld = ev.get("json_ld") or {}
    if not ld.get("accessible", True):
        return _item("C7.3", NOT_ACCESSIBLE,
                     "Page could not be read for structured data: %s"
                     % ld.get("reason", ""), defs)
    if not ld.get("present"):
        return _item("C7.3", MISSING,
                     "No LocalBusiness JSON-LD found.", defs)
    if ld.get("mismatch"):
        return _item("C7.3", MISSING,
                     "LocalBusiness JSON-LD does not match the visible page: %s"
                     % ld["mismatch"], defs)
    return _item("C7.3", PASS,
                 "LocalBusiness JSON-LD present and consistent with the visible page.",
                 defs)


def check_c74_m5(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C7.4 sitemap (M5) — 2 points."""
    sm = ev.get("sitemap") or {}
    if not sm.get("accessible", True):
        return _item("C7.4", NOT_ACCESSIBLE,
                     "Sitemap could not be read: %s" % sm.get("reason", ""), defs)
    if not sm.get("present"):
        return _item("C7.4", MISSING,
                     "No sitemap found at %s." % sm.get("checked_url", "the usual locations"),
                     defs)
    if not sm.get("valid"):
        return _item("C7.4", MISSING,
                     "Sitemap found but invalid: %s" % sm.get("reason", ""), defs)
    return _item("C7.4", PASS,
                 "Sitemap present and valid: %s." % sm.get("url", ""), defs)


# ---------------------------------------------------------------------------
# v2.25 Items (Spec s.6.11): searched town, nearby places, nearby ZIP, firm
# location, 24-hour service, readable website. Evidence from run_audit.py:
#   C2.5-C2.7: {"place_data": bool, "reason": str, "town_named": bool,
#               "nearby_places": [names within 25 mi, searched town excluded],
#               "nearby_zips": [ZIPs within 10 mi], "searched_zip": str}
#   C2.8: {"firm_zip": str|None, "miles": float|None, "source": str}
#   C5.3: {"h247": bool, "text": str}
#   C7.5: {"readable": bool}
# ---------------------------------------------------------------------------


def _no_place_data(item_id: str, ev: Dict[str, Any], defs: Definitions):
    if ev.get("place_data", True):
        return None
    # Not accessible (recorded as Missing with the "Not read" note, Spec v2.17), so the
    # read gap is classified (Spec v2.25 rule 2b): AI Sharc side unless the firm has no website.
    return _item(item_id, NOT_ACCESSIBLE,
                 "No place data: %s; this is not a finding that the website "
                 "names no places (Spec v2.24 s.13)."
                 % (ev.get("reason") or "the website could not be read"), defs)


def check_c25_town_named(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C2.5 searched town named on the website — 2 points (v2.25)."""
    nd = _no_place_data("C2.5", ev, defs)
    if nd:
        return nd
    town = ev.get("town") or "the searched town"
    if ev.get("town_named"):
        return _item("C2.5", PASS, "The website names %s (place record)." % town, defs)
    return _item("C2.5", MISSING,
                 "The website does not name %s; a region alone does not name "
                 "the town (Spec s.6.11)." % town, defs)


def check_c26_nearby_places(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C2.6 11 or more places within 25 miles named — 8 points (v2.25)."""
    nd = _no_place_data("C2.6", ev, defs)
    if nd:
        return nd
    places = sorted(set(ev.get("nearby_places") or []))
    n = len(places)
    shown = ", ".join(places[:15]) + (" and %d more" % (n - 15) if n > 15 else "")
    if n >= NEARBY_PLACE_MIN:
        return _item("C2.6", PASS,
                     "%d places within %d miles of %s named: %s."
                     % (n, NEARBY_PLACE_MILES, ev.get("searched_zip", "the searched ZIP"),
                        shown), defs)
    return _item("C2.6", MISSING,
                 "%d place(s) within %d miles of %s named%s; at least %d are "
                 "needed." % (n, NEARBY_PLACE_MILES,
                              ev.get("searched_zip", "the searched ZIP"),
                              (": " + shown) if n else "", NEARBY_PLACE_MIN), defs)


def check_c27_nearby_zip(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C2.7 a ZIP within 10 miles of the searched ZIP named — 5 points (v2.25)."""
    nd = _no_place_data("C2.7", ev, defs)
    if nd:
        return nd
    zips = sorted(set(ev.get("nearby_zips") or []))
    if zips:
        return _item("C2.7", PASS,
                     "ZIP(s) within %d miles of %s named: %s."
                     % (NEARBY_ZIP_MILES, ev.get("searched_zip", "the searched ZIP"),
                        ", ".join(zips[:12])), defs)
    return _item("C2.7", MISSING,
                 "No ZIP within %d miles of %s is named on the pages read."
                 % (NEARBY_ZIP_MILES, ev.get("searched_zip", "the searched ZIP")), defs)


def check_c28_firm_location(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C2.8 firm located within 10 miles of the searched ZIP — 6 points (v2.25)."""
    miles = ev.get("miles")
    if ev.get("firm_zip") is None or miles is None:
        row = _item("C2.8", MISSING,
                    "The firm's address could not be found on its website, "
                    "listings or the firm list.", defs)
        return row
    if miles <= FIRM_LOCATION_MILES:
        return _item("C2.8", PASS,
                     "Firm's address ZIP %s is %.1f miles from the searched ZIP "
                     "(%s)." % (ev["firm_zip"], miles, ev.get("source", "firm list")), defs)
    return _item("C2.8", MISSING,
                 "Firm's address ZIP %s is %.1f miles from the searched ZIP, "
                 "more than %d (%s)." % (ev["firm_zip"], miles, FIRM_LOCATION_MILES,
                                         ev.get("source", "firm list")), defs)


def check_c53_24_hour(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C5.3 24-hour service stated — 1 point (v2.25)."""
    if ev.get("h247"):
        return _item("C5.3", PASS, "24-hour service stated: %s."
                     % (ev.get("text") or "24/7"), defs)
    return _item("C5.3", MISSING,
                 "No 24-hour or 24/7 service statement on the website or listings.", defs)


def check_c75_readable_website(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C7.5 readable website — 2 points (v2.25)."""
    if ev.get("readable", True):
        return _item("C7.5", PASS, "The firm's own website was read.", defs)
    return _item("C7.5", MISSING, "No readable website.", defs)


ITEM_CHECKS = {
    "C1.1": check_c11_rating_readable,
    "C1.4": check_c14_review_volume,
    "C2.1": check_c21_area_page,
    "C2.2": check_c22_install_repair,
    "C2.3": check_c23_brands,
    "C2.4": check_c24_phone_booking,
    "C2.5": check_c25_town_named,
    "C2.6": check_c26_nearby_places,
    "C2.7": check_c27_nearby_zip,
    "C2.8": check_c28_firm_location,
    "C3.1": check_c31_licence,
    "G6.1": check_g61_google,
    "G6.2": check_g62_meta,
    "G6.3": check_g63_yelp,
    "C3.3": check_c33_insurance,
    "C4.2": check_c42_diagnostic_fee,
    "C4.3": check_c43_free_estimate_install,
    "C4.4": check_c44_free_estimate_repair,
    "C4.5": check_c45_financing,
    "C4.6": check_c46_warranty_years,
    "C5.1": check_c51_hours_readable,
    "C5.2": check_c52_hours_consistent,
    "C5.3": check_c53_24_hour,
    "C6.1": check_c61_phone,
    "C6.2": check_c62_founding_year,
    "G1": check_g1_exact_name,
    "C7.1": check_c71_m1,
    "C7.2": check_c72_m2,
    "C7.3": check_c73_m4,
    "C7.4": check_c74_m5,
    "C7.5": check_c75_readable_website,
}
assert tuple(ITEM_CHECKS) == ITEM_ORDER

# ---------------------------------------------------------------------------
# Section 6 Ranking Suggestions S1-S16 (Observed / Recommendation / Not
# checked) — Spec s.4.3 rule 8, s.9. Never scored, never affect the Grade.
# ---------------------------------------------------------------------------


def _suggestion(suggestion_id: str, result: str, evidence: str,
                defs: Definitions, category: Optional[str] = None) -> Row:
    return Row(0, "Ranking Suggestion", SUGGESTION_LABELS[suggestion_id],
               result, evidence, defs.why("lever", suggestion_id),
               category=category, lever_id=suggestion_id,
               code=SUGGESTION_CODES[suggestion_id])


def check_suggestion_booking_route(ev: Dict[str, Any], defs: Definitions) -> Row:
    lv = ev or {}
    if not lv.get("accessible", True):
        return _suggestion("booking_route", NOT_CHECKED,
                           "Booking route could not be checked: %s" % lv.get("reason", ""),
                           defs)
    if (lv.get("route") and lv.get("next_step") and lv.get("written_quote")):
        return _suggestion("booking_route", OBSERVED,
                           "Route (%s), what happens next (%s), and a quote in writing "
                           "before work (%s)." % (lv["route"], lv["next_step"], lv["written_quote"]),
                           defs)
    return _suggestion("booking_route", RECOMMENDATION,
                       "Booking route shown but the next step or a written quote before "
                       "work is not published.", defs)


def check_suggestion_availability(ev: Dict[str, Any], defs: Definitions) -> Row:
    lv = ev or {}
    if not lv.get("accessible", True):
        return _suggestion("availability", NOT_CHECKED,
                           "Availability could not be checked: %s" % lv.get("reason", ""),
                           defs)
    if lv.get("next_appointment") or lv.get("emergency_window") or lv.get("disclosed_test"):
        return _suggestion("availability", OBSERVED,
                           "Next appointment / emergency window published or proven by "
                           "a disclosed test: %s." % (lv.get("next_appointment")
                           or lv.get("emergency_window") or lv.get("disclosed_test")),
                           defs)
    return _suggestion("availability", RECOMMENDATION,
                       "No next appointment or emergency window published.",
                       defs)


def check_suggestion_price(ev: Dict[str, Any], defs: Definitions) -> Row:
    lv = ev or {}
    if not lv.get("accessible", True):
        return _suggestion("price", NOT_CHECKED,
                           "Price could not be checked: %s" % lv.get("reason", ""),
                           defs)
    if lv.get("diagnostic_fee") is not None and (lv.get("price_range") or lv.get("written_quote_process")):
        return _suggestion("price", OBSERVED,
                           "Diagnostic fee %s and %s."
                           % (lv["diagnostic_fee"], lv.get("price_range") or lv.get("written_quote_process")),
                           defs)
    return _suggestion("price", RECOMMENDATION,
                       "No diagnostic fee in dollars with a price range or written-quote "
                       "process published.", defs)


def check_suggestion_brand_coverage(ev: Dict[str, Any], defs: Definitions) -> Row:
    lv = ev or {}
    if not lv.get("accessible", True):
        return _suggestion("brand_coverage", NOT_CHECKED,
                           "Brand coverage could not be checked: %s" % lv.get("reason", ""),
                           defs)
    if lv.get("brands_listed"):
        return _suggestion("brand_coverage", OBSERVED,
                           "Brands / system types actually served are listed: %s."
                           % lv["brands_listed"], defs)
    return _suggestion("brand_coverage", RECOMMENDATION,
                       "No brands or system types actually served are listed.",
                       defs)


def check_suggestion_dispatch(ev: Dict[str, Any], defs: Definitions) -> Row:
    lv = ev or {}
    if not lv.get("accessible", True):
        return _suggestion("dispatch", NOT_CHECKED,
                           "Dispatch could not be checked: %s" % lv.get("reason", ""),
                           defs)
    if lv.get("disclosed_test") or lv.get("firm_evidence"):
        return _suggestion("dispatch", OBSERVED,
                           "Dispatch proven by a disclosed test or firm evidence: %s."
                           % (lv.get("disclosed_test") or lv.get("firm_evidence")),
                           defs)
    return _suggestion("dispatch", RECOMMENDATION,
                       "Service-area page alone does not prove dispatch.",
                       defs)


def check_suggestion_llms_txt(ev: Dict[str, Any], defs: Definitions) -> Row:
    lv = ev or {}
    if not lv.get("accessible", True):
        return _suggestion("llms_txt", NOT_CHECKED,
                           "llms.txt could not be checked: %s" % lv.get("reason", ""),
                           defs)
    if lv.get("exists") and lv.get("lists_services") and lv.get("lists_area"):
        return _suggestion("llms_txt", OBSERVED,
                           "/llms.txt exists, is reachable, and lists services and the "
                           "service area.", defs)
    if lv.get("exists"):
        return _suggestion("llms_txt", RECOMMENDATION,
                           "/llms.txt exists but does not list services and the service area.",
                           defs)
    return _suggestion("llms_txt", RECOMMENDATION,
                       "No /llms.txt found.", defs)


def _statement_suggestion(sid: str, ev: Dict[str, Any], what: str,
                          defs: Definitions, hvac_only: bool = False) -> Row:
    """Shared shape for the v2.14 website-statement suggestions S7, S8,
    S10 and S12: Observed when the website states it (wording and URL
    recorded), Recommendation when the pages read do not, Not checked when
    the website could not be read (or, for an HVAC-only suggestion, the
    trade is not HVAC)."""
    lv = ev or {}
    if hvac_only and (lv.get("trade") or "HVAC") != "HVAC":
        return _suggestion(sid, NOT_CHECKED,
                           "Does not apply: HVAC only; recorded as Not checked "
                           "for %s firms." % lv.get("trade"),
                           defs)
    if not lv.get("accessible", False):
        return _suggestion(sid, NOT_CHECKED,
                           "%s could not be checked: %s"
                           % (what[0].upper() + what[1:], lv.get("reason", "")), defs)
    if lv.get("statement"):
        return _suggestion(sid, OBSERVED,
                           "Website states %s: \"%s\"%s."
                           % (what, lv["statement"],
                              (" (%s)" % lv["url"]) if lv.get("url") else ""), defs)
    return _suggestion(sid, RECOMMENDATION,
                       "The pages read do not state %s." % what, defs)


def check_suggestion_epa_608(ev: Dict[str, Any], defs: Definitions) -> Row:
    """S7 EPA 608 certification stated (HVAC only)."""
    return _statement_suggestion("epa_608", ev, "EPA 608 certification", defs,
                                 hvac_only=True)


def check_suggestion_rebates(ev: Dict[str, Any], defs: Definitions) -> Row:
    """S8 Utility and tax rebates stated."""
    return _statement_suggestion("rebates", ev,
                                 "the utility or tax rebates available", defs)


def check_suggestion_bing_apple_maps(ev: Dict[str, Any], defs: Definitions) -> Row:
    """S9 Bing Places and Apple Maps listings: Observed if a listing
    matching the firm's name and phone is found on both; Not checked while
    neither can be checked automatically (Spec s.4.3 rule 8). Evidence, when
    a read exists: {"bing": {"status", "match"}, "apple": {...}}."""
    lv = ev or {}
    bing, apple = lv.get("bing") or {}, lv.get("apple") or {}
    checked = [p for p in (bing, apple) if p.get("status") in ("found", "absent")]
    if len(checked) < 2:
        return _suggestion("bing_apple_maps", NOT_CHECKED,
                           "Bing Places and Apple Maps cannot be checked "
                           "automatically yet.", defs)
    if all(p.get("status") == "found" and p.get("match") is True for p in (bing, apple)):
        return _suggestion("bing_apple_maps", OBSERVED,
                           "A listing matching the firm's name and phone is on "
                           "both Bing Places and Apple Maps.", defs)
    return _suggestion("bing_apple_maps", RECOMMENDATION,
                       "A matching listing was not found on both Bing Places "
                       "(%s) and Apple Maps (%s)."
                       % (bing.get("status"), apple.get("status")), defs)


def check_suggestion_repair_or_replace(ev: Dict[str, Any], defs: Definitions) -> Row:
    """S10 Repair-or-replace guidance."""
    return _statement_suggestion("repair_or_replace", ev,
                                 "when to repair and when to replace", defs)


def check_suggestion_install_estimate(ev: Dict[str, Any], defs: Definitions) -> Row:
    """S11 Installation estimate contents: Observed if the website states,
    for each line of the firm's trade (S11_LINES — HVAC: permits, removal
    of the old unit, thermostat, ductwork; plumbing, electrical and roofing
    lists approved by Tim 2026-11-28), whether an installation estimate
    covers it. A trade with no list is Not checked."""
    lv = ev or {}
    trade = lv.get("trade") or "HVAC"
    lines = S11_LINES.get(trade)
    if not lines:
        return _suggestion("install_estimate_contents", NOT_CHECKED,
                           "No installation estimate lines are set for %s." % trade,
                           defs)
    if not lv.get("accessible", False):
        return _suggestion("install_estimate_contents", NOT_CHECKED,
                           "Installation estimate contents could not be checked: %s"
                           % lv.get("reason", ""), defs)
    covers = lv.get("covers") or {}
    missing = [k for k, _ in lines if not covers.get(k)]
    detail = "; ".join("%s: %s" % (label, "stated" if covers.get(k) else "not stated")
                       for k, label in lines)
    if not missing:
        return _suggestion("install_estimate_contents", OBSERVED,
                           "The website states what an installation estimate "
                           "covers (%s)." % detail, defs)
    return _suggestion("install_estimate_contents", RECOMMENDATION,
                       "The website does not state, for every line, whether an "
                       "installation estimate covers it (%s)." % detail, defs)


def check_suggestion_sales_visit(ev: Dict[str, Any], defs: Definitions) -> Row:
    """S12 Answers to sales-visit questions: Observed when the website
    answers at least one common sales-visit question for the firm's trade
    (S12_EXAMPLES, approved by Tim 2026-11-28). A trade with no list is Not
    checked."""
    lv = dict(ev or {})
    trade = lv.get("trade") or "HVAC"
    if trade not in S12_EXAMPLES:
        return _suggestion("sales_visit_answers", NOT_CHECKED,
                           "No sales-visit questions are set for %s." % trade, defs)
    answers = lv.get("answers") or []
    if answers and not lv.get("statement"):
        lv["statement"] = "; ".join(answers)
    return _statement_suggestion("sales_visit_answers", lv,
                                 "answers to common sales-visit questions", defs)


def check_suggestion_warranty_details(ev: Dict[str, Any], defs: Definitions) -> Row:
    """S13 Warranty details beyond C4.6: Observed if the website states all
    four of the repair warranty, registration, transfer to a new owner,
    and how to make a claim; the lines found are recorded."""
    lv = ev or {}
    if not lv.get("accessible", False):
        return _suggestion("warranty_details", NOT_CHECKED,
                           "Warranty details could not be checked: %s"
                           % lv.get("reason", ""), defs)
    lines = lv.get("lines") or {}
    found = [k for k in S13_LINES if lines.get(k)]
    missing = [k for k in S13_LINES if not lines.get(k)]
    if not missing:
        return _suggestion("warranty_details", OBSERVED,
                           "All four warranty details stated: %s." % ", ".join(found),
                           defs)
    return _suggestion("warranty_details", RECOMMENDATION,
                       "Warranty details found: %s; not stated: %s."
                       % (", ".join(found) or "none", ", ".join(missing)), defs)


def check_suggestion_location_page(ev: Dict[str, Any], defs: Definitions) -> Row:
    """S14 Location page for the searched area (Spec v2.15 s.4.3 rule 8):
    Observed if a page read has the searched ZIP or an area name on the
    town's area search terms list in its page title or main heading,
    together with the town; the URL is recorded."""
    lv = ev or {}
    if not lv.get("accessible", False):
        return _suggestion("location_page", NOT_CHECKED,
                           "Location page could not be checked: %s" % lv.get("reason", ""),
                           defs)
    if lv.get("url"):
        return _suggestion("location_page", OBSERVED,
                           "Page titled \"%s\" names %s (%s)."
                           % (lv.get("title", ""), lv.get("term", ""), lv["url"]), defs)
    terms = lv.get("terms") or []
    return _suggestion("location_page", RECOMMENDATION,
                       "No page read has %s in its title or main heading with the town."
                       % (" or ".join(terms[:3]) or "the ZIP or area name"), defs)


def check_suggestion_area_structured_data(ev: Dict[str, Any], defs: Definitions) -> Row:
    """S15 Service area in structured data and llms.txt (Spec v2.15 s.4.3
    rule 8): Observed if areaServed or llms.txt names the searched ZIP or an
    area name on the list; the town alone is a Recommendation."""
    lv = ev or {}
    if not lv.get("accessible", False):
        return _suggestion("area_structured_data", NOT_CHECKED,
                           "Structured data and llms.txt could not be checked: %s"
                           % lv.get("reason", ""), defs)
    if lv.get("found"):
        return _suggestion("area_structured_data", OBSERVED,
                           "%s names %s." % (lv.get("where", ""), lv["found"]), defs)
    if lv.get("town_only"):
        return _suggestion("area_structured_data", RECOMMENDATION,
                           "%s names the town only, not the ZIP or the area name."
                           % lv.get("town_only"), defs)
    return _suggestion("area_structured_data", RECOMMENDATION,
                       "Neither areaServed in the structured data nor llms.txt names "
                       "the ZIP or the area name.", defs)


def check_suggestion_listing_service_area(ev: Dict[str, Any], defs: Definitions) -> Row:
    """S16 Listings show the same service area (Spec v2.15 s.4.3 rule 8):
    Not checked while no listing source the audit reads shows a service
    area (the Google Places API returns none; Bing and Apple cannot be
    checked automatically)."""
    lv = ev or {}
    if lv.get("listing_area_includes"):
        return _suggestion("listing_service_area", OBSERVED,
                           "%s shows a service area including %s."
                           % (lv.get("listing", "A listing"), lv["listing_area_includes"]), defs)
    if lv.get("listing_area_read"):
        return _suggestion("listing_service_area", RECOMMENDATION,
                           "%s shows a service area that does not include the town or ZIP."
                           % lv.get("listing", "The listing"), defs)
    return _suggestion("listing_service_area", NOT_CHECKED,
                       "Not checked: no listing source the audit reads shows a service "
                       "area yet (Spec v2.15 s.4.3 rule 8).", defs)


# Section 6 suggestions that are decided from listings, so a firm with no
# readable website still gets them (Spec v2.21 s.9: S17).
LISTING_SUGGESTION_IDS = ("facebook_pages", "rating_consistency")

FB_PHONE_FIX = ("Your Facebook page%s shows %s; your website shows %s. Use the "
                "same number on both.")
FB_LINK_FIX = ("Link your Facebook page%s from your website, or merge or close it "
               "if it is a duplicate.")
FB_LOCAL_FIX = ("Set up your Facebook page as a local business (category, address or "
                "service area, phone and hours, with the same name and phone as your "
                "website) so Meta's place search can find it.")
FB_NONE_FIX = ("Set up a Facebook Page for the business as a local business, with "
               "the same name and phone as your website, and link it from your website.")


def _fb_key(url: str) -> str:
    """facebook.com/<name or number> -> the lower-case first path part, for
    comparing two links (profile.php?id=N -> N; people/<name>/<N> -> N)."""
    u = re.sub(r"^https?://", "", (url or "").strip().lower())
    u = re.sub(r"^(www\.|m\.|web\.|business\.)", "", u)
    u = re.sub(r"^facebook\.com/", "", u)
    m = re.match(r"profile\.php\?id=(\d+)", u)
    if m:
        return m.group(1)
    m = re.match(r"(?:pg/)?people/[^/]+/(\d+)", u)
    if m:
        return m.group(1)
    return re.split(r"[/?#]", u)[0]


def check_suggestion_facebook_pages(ev: Dict[str, Any], defs: Definitions) -> Row:
    """S17 Facebook pages (Spec v2.21 s.9, s.4.3 rule 8; Tim 2026-12-12).

    Evidence: meta_checked (the Meta place lookup has checked the firm),
    meta_found (it found the firm's Meta place), meta_page_url (the firm's
    Facebook page link, from the lookup or the firm list), page_source
    ("Meta place" or "firm list"), meta_phone and meta_phone_match (True / False / None),
    website_phones (list), site_links (facebook.com page links on the
    website pages read), no_site (True when there is no readable website).

    Pages linked from the website are listed, not read (Facebook pages need
    a sign-in; automated reads are not allowed): a page's phone is compared
    only through the Meta place. A number-form link and a name-form link may
    be the same page; when they cannot be told apart neither is called
    unlinked.
    """
    lv = ev or {}
    page = (lv.get("meta_page_url") or "").strip()
    links = []
    for u in lv.get("site_links") or []:
        if u and _fb_key(u) not in {_fb_key(x) for x in links}:
            links.append(u)
    no_site = bool(lv.get("no_site"))
    # A Meta place is the business record behind a Facebook page: when the
    # place was found but its page link is not known, the page still exists
    # (Spec v2.21 s.9; fixed 2026-12-12 — 242 such firms were told to set one up).
    place_ref = ""
    if not page and lv.get("meta_found"):
        place_ref = ("your Facebook page (Meta place %s; page link not known)"
                     % (lv.get("meta_place_id") or "found"))
    if not lv.get("meta_checked") and not page and not links:
        return _suggestion("facebook_pages", NOT_CHECKED,
                           "Not checked: the Meta place lookup has not checked this firm "
                           "and the website links to no Facebook page.", defs)
    listed = []
    if place_ref:
        listed.append(place_ref[5:])
    if page:
        listed.append("%s (%s)" % (page, "the firm's Meta place"
                                   if lv.get("page_source", "Meta place") == "Meta place"
                                   else "on the firm list"))
    for u in links:
        if not page or _fb_key(u) != _fb_key(page):
            listed.append("%s (linked from the website)" % u)
    fixes = []
    phone_ok = lv.get("meta_phone_match")
    if (page or place_ref) and phone_ok is False:
        fixes.append(FB_PHONE_FIX % ((" " + page) if page else "", lv.get("meta_phone") or "no phone",
                                     ", ".join(lv.get("website_phones") or []) or
                                     "no phone"))
    if page and not links:
        fixes.append(FB_LINK_FIX % (" " + page) + (" (once the business has a website)"
                                           if no_site else ""))
    elif page and links:
        keys = {_fb_key(u) for u in links}
        pk = _fb_key(page)
        numeric = pk.isdigit() or any(k.isdigit() for k in keys)
        if pk not in keys and not numeric:
            fixes.append(FB_LINK_FIX % (" " + page))
    if place_ref and not links:
        fixes.append(FB_LINK_FIX % "" + (" (once the business has a website)"
                                         if no_site else ""))
    elif not page and not links:
        fixes.append(FB_NONE_FIX)
    elif lv.get("meta_checked") and not lv.get("meta_found") and (page or links):
        fixes.append(FB_LOCAL_FIX)
    pages_text = ("Facebook pages found: %s." % "; ".join(listed)) if listed else \
        "No Facebook page found for the firm."
    if fixes:
        return _suggestion("facebook_pages", RECOMMENDATION,
                           "%s %s" % (pages_text, " ".join(fixes)), defs)
    if not page and place_ref:
        return _suggestion("facebook_pages", OBSERVED,
                           pages_text + " The Meta place's phone matches the website; the "
                           "website's Facebook link could not be compared with the place "
                           "(its page link is not known).", defs)
    if not page:
        return _suggestion("facebook_pages", NOT_CHECKED,
                           "%s The Meta place lookup has not checked this firm, so the "
                           "page's phone was not compared (Facebook pages are not read)."
                           % pages_text, defs)
    if _fb_key(page) not in {_fb_key(u) for u in links}:
        pages_text += (" The website's link and the Meta place's page are in different "
                       "link forms; check that they are the same page.")
    if phone_ok:
        note = " The Meta place's phone matches the website."
    elif not lv.get("meta_found"):
        note = (" The page's phone was not compared: no Meta place was read for the "
                "firm, and Facebook pages are not read.")
    else:
        note = " The website shows no phone to compare."
    return _suggestion("facebook_pages", OBSERVED, pages_text + note, defs)


def check_suggestion_rating_consistency(ev: Dict[str, Any], defs: Definitions) -> Row:
    """S18 Ratings agree across sources (Spec v2.29 s.9; C1.2 until v2.28,
    0 points since v2.25; Tim 2026-12-17). The C1.2 rule, as advice: with
    fewer than two readable figures it is Not checked (no gap); a website
    figure that contradicts a platform, or one platform quoted two ways, is a
    Recommendation; figures that agree, or differ only between platforms, are
    Observed."""
    row = check_c12_rating_figures(ev, defs)
    text = row.evidence
    if text.startswith(NOT_READ_PREFIX):
        text = text[len(NOT_READ_PREFIX):]
    if row.result == NOT_ACCESSIBLE or row.evidence.startswith(NOT_READ_PREFIX):
        return _suggestion("rating_consistency", NOT_CHECKED,
                           "Not checked: %s" % text, defs)
    if row.result in (MISSING, CONFLICT):
        return _suggestion("rating_consistency", RECOMMENDATION,
                           "%s Make the rating your website quotes match your listings, "
                           "or link to them instead of quoting a figure." % text, defs)
    return _suggestion("rating_consistency", OBSERVED, text, defs)


SUGGESTION_CHECKS = {
    "booking_route": check_suggestion_booking_route,
    "availability": check_suggestion_availability,
    "price": check_suggestion_price,
    "brand_coverage": check_suggestion_brand_coverage,
    "dispatch": check_suggestion_dispatch,
    "llms_txt": check_suggestion_llms_txt,
    "epa_608": check_suggestion_epa_608,
    "rebates": check_suggestion_rebates,
    "bing_apple_maps": check_suggestion_bing_apple_maps,
    "repair_or_replace": check_suggestion_repair_or_replace,
    "install_estimate_contents": check_suggestion_install_estimate,
    "sales_visit_answers": check_suggestion_sales_visit,
    "warranty_details": check_suggestion_warranty_details,
    "location_page": check_suggestion_location_page,
    "area_structured_data": check_suggestion_area_structured_data,
    "listing_service_area": check_suggestion_listing_service_area,
    "facebook_pages": check_suggestion_facebook_pages,
    "rating_consistency": check_suggestion_rating_consistency,
}
assert tuple(SUGGESTION_CHECKS) == SUGGESTION_IDS

# v1.22 names, kept as aliases (run_c7_sweep.py imports check_lever_llms_txt).
check_lever_booking_route = check_suggestion_booking_route
check_lever_availability = check_suggestion_availability
check_lever_price = check_suggestion_price
check_lever_brand_coverage = check_suggestion_brand_coverage
check_lever_dispatch = check_suggestion_dispatch
check_lever_llms_txt = check_suggestion_llms_txt
LEVER_CHECKS = SUGGESTION_CHECKS


# ---------------------------------------------------------------------------
# Section 4 Ranking Suggestion C3.2 (Complete / Suggested / Not checked)
# ---------------------------------------------------------------------------


BBB_SUGGESTION = ("Review and respond to any complaints on your BBB profile, "
                  "and keep your BBB accreditation and rating consistent with "
                  "what your website says.")
BBB_GET_LISTED = ("A business not on BBB can add itself for free at "
                  "https://www.bbb.org/get-listed.")


def check_section4_bbb(ev: Dict[str, Any], defs: Definitions) -> Row:
    """C3.2 BBB accreditation and rating consistent with bbb.org — Ranking
    Suggestion, Section 4, not scored (Spec v2.19 s.6.3, s.4.3 rule 8).

    From v2.19 (Tim, 2026-12-11) the audit does not read bbb.org or any BBB
    data, so C3.2 is Not checked for every firm (shown as SUGGESTED) and
    carries the suggestion to review and respond to complaints on the BBB
    profile, with a link: the firm's profile address when a public web
    search returned it and it matched the firm's name and town
    (ev["bbb"]["profile_url"]), otherwise a bbb.org search link built from
    the firm's name and town (ev["bbb"]["search_url"])."""
    bbb = ev.get("bbb") or {}
    category, label = SECTION_4_SUGGESTIONS["C3.2"]
    profile = bbb.get("profile_url") or ""
    search = bbb.get("search_url") or ""
    if profile:
        link = "Your BBB profile: %s." % profile
    elif search:
        link = ("Find your BBB profile here: %s. If you have no BBB profile, %s"
                % (search, BBB_GET_LISTED[0].lower() + BBB_GET_LISTED[1:]))
    else:
        link = BBB_GET_LISTED
    text = "%s %s (BBB data is not read by the audit, Spec v2.19 s.6.3.)" % (
        BBB_SUGGESTION, link)
    return Row(0, "Ranking Suggestion", label, NOT_CHECKED, text,
               defs.why("item", "C3.2"), category=category, item_id="C3.2")


SECTION_4_SUGGESTION_CHECKS = {
    "C3.2": check_section4_bbb,
}

# ---------------------------------------------------------------------------
# Website access and identity (Spec s.4.1.1, s.5, s.6.6)
# ---------------------------------------------------------------------------


def website_access(website: Dict[str, Any]) -> tuple:
    """Website access under the two-method rule (Spec s.4.1.1, s.5).
    Returns (outcome, reason) where outcome is "ok", "no_readable_website"
    or "unverified".

    website keys (from the runner): has_website (bool); readable (bool —
    some method produced text); unreadable (bool — BOTH methods failed);
    reason (the Inability to Access Website Reason code recorded for the
    initial read or the page read, e.g. DEAD / PARKED / BLOCKED / JS-ONLY /
    PROXY-REFUSED, or ""); rendered_failed (bool — the rendered read was
    attempted and failed); rendered_reason (its reason code, e.g.
    PROXY-REFUSED, or "").

      * no website after the minimum discovery set -> NO-WEBSITE
      * PARKED / SUSPENDED / WRONG-CONTENT recorded from the page read -> flag
      * both methods failed, firm-side code -> flag
      * both methods failed, BLOCKED / JS-ONLY, the rendered failure not on
        AI Sharc's side -> flag
      * AI Sharc-side reason (either method) -> unverified
      * no readable text and the rendered read did not decide -> unverified
    """
    if not website.get("has_website", True):
        return "no_readable_website", "NO-WEBSITE"
    reason = website.get("reason") or ""
    rendered_reason = website.get("rendered_reason") or ""
    if reason in PAGE_READ_REASONS:
        return "no_readable_website", reason
    both_failed = bool(website.get("unreadable")) or (
        not website.get("readable", True) and bool(website.get("rendered_failed")))
    if both_failed:
        if reason in AI_SHARC_SIDE_REASONS or reason in SECOND_NETWORK_REASONS:
            return "unverified", reason
        if reason in FIRM_SIDE_REASONS:
            return "no_readable_website", reason
        if reason in RENDER_DECIDED_REASONS:
            if rendered_reason in AI_SHARC_SIDE_REASONS:
                return "unverified", rendered_reason
            return "no_readable_website", reason
        return "unverified", reason or "UNKNOWN"
    if not website.get("readable", True):
        return "unverified", reason or "RENDER-UNDECIDED"
    return "ok", ""


def identity_check(ev: Dict[str, Any]) -> Dict[str, Any]:
    """Identity not confirmed (Spec v2.14 s.6.6). The website names a
    different business from its listings — not a name variant — and
    nothing ties the website to at least one listing: the same phone, the
    same street address, or the same licence number.

    Evidence: website_name; listing_names {platform: name}; ties {phone,
    address, licence} (True / False); name_variant (optional override,
    True / False); website_other_location (optional: the website names
    another town or state — set by a page check or a person; the harness
    does not detect it yet).

    Returns {"not_confirmed": bool, "decided": bool, "note": str,
    "human_review": bool}. Undecided (no website name or no listing read)
    never caps the grade."""
    ev = ev or {}
    site = ev.get("website_name")
    listings = {k: v for k, v in (ev.get("listing_names") or {}).items() if v}
    if not site or not listings:
        return {"not_confirmed": False, "decided": False, "human_review": False,
                "note": "Identity not tested: %s."
                % ("no website name read" if not site else "no listing read")}
    ties = {k: bool(v) for k, v in (ev.get("ties") or {}).items()}
    tied = [k for k, v in ties.items() if v]
    if ev.get("name_variant") is not None:
        variant = bool(ev["name_variant"])
    else:
        variant = any(names_are_variants(site, n) for n in listings.values())
    other_location = bool(ev.get("website_other_location"))
    different = (not variant) or other_location
    names_desc = "website %r; listings %s" % (
        site, ", ".join(("%s (name not stored, Spec v2.14 s.4)" % k) if _redacted(k)
                        else "%s %r" % (k, v) for k, v in sorted(listings.items())))
    if tied:
        return {"not_confirmed": False, "decided": True, "human_review": False,
                "note": "Website tied to a listing by %s (%s)."
                % (", ".join(sorted(tied)), names_desc)}
    if different:
        return {"not_confirmed": True, "decided": True, "human_review": True,
                "note": "Identity not confirmed: the website names a different "
                "business from its listings and no phone, street address or "
                "licence number ties them (%s). Grade capped at D (Spec v2.14 "
                "s.6.6, s.8)." % names_desc}
    differs = any(norm_text(site) != norm_text(n) for n in listings.values())
    return {"not_confirmed": False, "decided": True, "human_review": differs,
            "note": "Name variant with no phone, address or licence tie (%s); "
            "not capped — a person should confirm it is the same business."
            % names_desc if differs else "Website name matches the listings (%s)."
            % names_desc}


# ---------------------------------------------------------------------------
# Read gaps (Spec v2.25 s.4.3 rule 2b): whose gap is a "Not read" Item?
# ---------------------------------------------------------------------------

GAP_FIRM = "firm"
GAP_AISHARC = "aisharc"


def classify_read_gap(row: Row, nrw_reason: Optional[str] = None) -> None:
    """Set row.gap_side and row.gap_reason for an Item recorded with a
    "Not read" note. An Item is firm side only where rule 2b says so; any
    other read gap is AI Sharc side. Items that were read (no "Not read"
    note) are left alone: a plain Missing is a finding about the firm."""
    if row.row_type != "Item" or row.result not in (MISSING, NOT_ACCESSIBLE):
        return
    text = row.evidence or ""
    if not (text.startswith(NOT_READ_PREFIX) or row.result == NOT_ACCESSIBLE):
        return
    t = text.lower()
    side, reason = GAP_AISHARC, "NOT-READ"
    if t.find("no readable website") >= 0 and nrw_reason:
        side, reason = GAP_FIRM, nrw_reason
    elif "audit unverified" in t:
        side, reason = GAP_AISHARC, "AUDIT-UNVERIFIED"
    elif row.item_id == "G6.2":
        if "no meta place id" in t or "has not been checked" in t:
            reason = "META-NOT-LOOKED-UP"
        else:
            reason = "META-NOT-READ"
    elif row.item_id == "G6.1":
        if "no results for any search" in t:
            side, reason = GAP_FIRM, "NO-GOOGLE-LISTING"
        elif "name and street address match" in t:
            side, reason = GAP_FIRM, "GOOGLE-PHONE-DIFFERS"
        else:
            reason = "NO-SINGLE-MATCH"
    elif row.item_id == "G6.3":
        if "yelp-api-failed" in t:
            reason = "YELP-API-FAILED"
        elif "403" in t or "blocked" in t:
            reason = "YELP-BLOCKED"
        else:
            reason = "YELP-NOT-READ"
    elif row.item_id in ("C1.1", "C1.4"):
        if "no listing exists on any platform" in t:
            side, reason = GAP_FIRM, "NO-LISTING"
        else:
            reason = "NO-LISTING-CONFIRMED"
    elif row.item_id in ("C7.1", "C7.4"):
        if row.item_id == "C7.4" and "http 404" in t:
            side, reason = GAP_FIRM, "NO-SITEMAP"
        else:
            reason = "PAGE-NOT-READ"
    elif row.item_id == "C7.2":
        reason = "PAGE-NOT-READ"
    row.gap_side, row.gap_reason = side, reason


def strong_listing_check(sl: Dict[str, Any], item_rows: List[Row]) -> Dict[str, Any]:
    """Strong listing (Spec v2.25 s.5): a confirmed Google or Yelp listing
    (G6.1 or G6.3 passed) with a rating of at least 4.5 on at least 100
    reviews. `sl` holds per platform {"rating": float, "reviews": int},
    read at audit time and used in memory only; the result stored is the
    yes/no and the platform, never the figures."""
    passed = {r.item_id for r in item_rows if r.result in PASSED_ITEM_RESULTS}
    for platform, item_id in (("google", "G6.1"), ("yelp", "G6.3")):
        v = (sl or {}).get(platform) or {}
        if item_id not in passed or v.get("rating") is None or v.get("reviews") is None:
            continue
        if (float(v["rating"]) >= STRONG_LISTING_MIN_RATING
                and int(v["reviews"]) >= STRONG_LISTING_MIN_REVIEWS):
            return {"strong": True, "platform": platform}
    checked = any(((sl or {}).get(p) or {}).get("rating") is not None for p in ("google", "yelp"))
    return {"strong": False, "platform": None, "checked": checked}


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


@dataclass
class AuditResult:
    firm: str
    query: str
    town_zip: str
    date_checked: str
    spec_version: str
    rows: List[Row] = field(default_factory=list)
    grade: str = ""              # "" = no grade assigned (unverified audit)
    points_grade: str = ""       # the band from the points alone, before a cap
    total_points: int = 0
    points_earned: int = 0       # v2.35: points of the passed Items, before scaling
    points_checked: int = 100    # v2.35: 100 minus the points of Items with an AI Sharc-side gap
    high_issues: int = 0
    passed_items: int = 0
    website_unreadable: bool = False
    unverified: bool = False
    unverified_reason: str = ""
    no_readable_website: bool = False
    access_reason: Optional[str] = None   # Inability to Access Website Reason when flagged
    identity_not_confirmed: bool = False
    area_not_confirmed: bool = False
    strong_listing: Optional[str] = None   # v2.25: 'yes' | 'no' | None (not applicable)
    strong_listing_platform: Optional[str] = None
    identity_note: str = ""
    flags: List[str] = field(default_factory=list)
    grade_cap_reason: str = ""
    human_review: List[Row] = field(default_factory=list)
    category_results: Dict[str, str] = field(default_factory=dict)
    category_scores: Dict[str, int] = field(default_factory=dict)
    section_4_suggestions: List[Row] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "firm": self.firm,
            "query": self.query,
            "town_zip": self.town_zip,
            "date_checked": self.date_checked,
            "spec_version": self.spec_version,
            "grade": self.grade,
            "points_grade": self.points_grade,
            "total_points": self.total_points,
            "points_earned": self.points_earned,
            "points_checked": self.points_checked,
            "high_issues": self.high_issues,
            "passed_items": self.passed_items,
            "website_unreadable": self.website_unreadable,
            "unverified": self.unverified,
            "unverified_reason": self.unverified_reason,
            "no_readable_website": self.no_readable_website,
            "access_reason": self.access_reason,
            "identity_not_confirmed": self.identity_not_confirmed,
            "area_not_confirmed": self.area_not_confirmed,
            "strong_listing": self.strong_listing,
            "strong_listing_platform": self.strong_listing_platform,
            "identity_note": self.identity_note,
            "flags": list(self.flags),
            "grade_cap_reason": self.grade_cap_reason,
            "category_results": self.category_results,
            "category_scores": self.category_scores,
            "rows": [r.as_dict() for r in self.rows],
            "section_4_suggestions": [r.as_dict()
                                      for r in self.section_4_suggestions],
            "human_review": [r.as_dict() for r in self.human_review],
        }


_ACCESS_REASON_TEXT = {
    "NO-WEBSITE": "the minimum discovery set found no own website for the firm",
    "CERT-INVALID": "the site's TLS certificate is expired or invalid",
    "PARKED": "the domain serves a parking / domain-for-sale page",
    "DEAD": "the domain does not resolve or the server does not respond",
    "SUSPENDED": "the hosting account is suspended",
    "WRONG-CONTENT": "the URL returns content for a different business",
    "BLOCKED": "the site refuses the audit's reads and the rendered read also failed",
    "JS-ONLY": "the page needs JavaScript and the rendered read also failed",
    "NO-RESPONSE": "the audit server got no answer although the domain resolves; "
                   "a read from a second network decides",
}


def access_reason_text(reason: str) -> str:
    """Human-readable text for an Inability to Access Website Reason."""
    return _ACCESS_REASON_TEXT.get(reason, reason)


def _category_rows(item_rows: List[Row], result: "AuditResult",
                   seq: int, note: Optional[str] = None) -> tuple:
    rows = []
    for category in CATEGORY_ORDER:
        seq += 1
        cat_items = [r for r in item_rows if r.category == category]
        earned = sum(r.points for r in cat_items)
        available = CATEGORY_POINTS[category]
        result.category_scores[category] = earned
        result.category_results[category] = "%d of %d points" % (earned, available)
        if note:
            evidence_text = note
        else:
            passed_n = sum(1 for r in cat_items if r.result in PASSED_ITEM_RESULTS)
            failed_labels = ["%s (%s)" % (r.item_id, r.label) for r in cat_items
                             if r.result in FAILED_ITEM_RESULTS]
            evidence_text = "%d of %d Items passed; %d of %d points." % (
                passed_n, len(cat_items), earned, available)
            if failed_labels:
                evidence_text += " Failed Items: %s." % "; ".join(failed_labels)
        rows.append(Row(seq, "Category result", category,
                        result.category_results[category], evidence_text,
                        "A Category's score is the sum of the points of the "
                        "Items in it that passed (Spec s.8).",
                        category=category, points=earned,
                        points_available=available))
    return rows, seq


def _carried_over(row: "Row", item_id: str, carried: Dict[str, Any], defs: "Definitions") -> "Row":
    """Spec v2.36 s.4.3 rule 2c: the firm's last good reading of the Item (no read gap, last 45 days),
    scored as it was and dated; the row unchanged when there is none. A carried-over reading is never
    carried over again (the lookup skips rows whose evidence starts with the carry-over prefix)."""
    c = carried.get(item_id) or {}
    if not c.get("result") or c["result"] not in (PASS, PASS_WITH_WARNING, MISSING, CONFLICT) \
            or (c.get("note") or "").startswith("Carried over from"):
        return row
    new = _item(item_id, c["result"], (CARRY_PREFIX % c.get("date", "?")) + (c.get("note") or ""), defs)
    new.seq = row.seq
    new.gap_side = None
    new.gap_reason = None
    return new


def score_audit(firm: str, query: str, town_zip: str, date_checked: str,
                evidence: Dict[str, Any], defs: Definitions,
                spec_version: str = SPEC_VERSION) -> AuditResult:
    """Score one audit from its evidence. Returns the 51 rows (26 Items, 7
    Category results, 16 Section 6 Ranking Suggestions, C3.2) plus the
    grade, counts and flags (Spec v2.14 s.5, s.8, s.13)."""
    result = AuditResult(firm=firm, query=query, town_zip=town_zip,
                         date_checked=date_checked, spec_version=spec_version)
    items_ev = evidence.get("items", {}) or {}
    levers_ev = evidence.get("levers", {}) or {}
    rows: List[Row] = []
    seq = 0

    website = evidence.get("website") or {}
    result.website_unreadable = bool(website.get("unreadable"))
    outcome, reason = website_access(website)

    if outcome == "unverified":
        # A reason on AI Sharc's side, or a read the rendered method has not
        # decided: no grade, not ranked, until a re-check (Spec s.5). The 51
        # rows are still emitted so the audit reconciles (Spec s.13).
        result.unverified = True
        result.unverified_reason = reason
        note = ("Not scored — audit unverified (%s); no grade is assigned "
                "until a re-check verifies the site." % reason)
        item_rows = []
        for item_id in ITEM_ORDER:
            seq += 1
            row = _item(item_id, NOT_ACCESSIBLE, note, defs, human_review=True,
                        review_reason="Website access unverified (%s); Item not "
                        "scored." % reason)
            row.seq = seq
            item_rows.append(row)
        for r in item_rows:
            classify_read_gap(r)
        rows.extend(item_rows)
        cat_rows, seq = _category_rows(item_rows, result, seq,
                                       note="No points — audit unverified")
        rows.extend(cat_rows)
        for sid in SUGGESTION_IDS:
            seq += 1
            row = _suggestion(sid, NOT_CHECKED, note, defs)
            row.seq = seq
            rows.append(row)
        section_4 = []
        for item_id in SECTION_4_SUGGESTION_IDS:
            seq += 1
            category, label = SECTION_4_SUGGESTIONS[item_id]
            row = Row(seq, "Ranking Suggestion", label, NOT_CHECKED, note,
                      defs.why("item", item_id), category=category, item_id=item_id)
            section_4.append(row)
            rows.append(row)
        result.section_4_suggestions = section_4
        result.rows = rows
        result.human_review = [r for r in rows if r.human_review]
        _reconcile(result, item_rows)
        return result

    nrw = outcome == "no_readable_website"
    if nrw:
        result.no_readable_website = True
        result.access_reason = reason
        result.flags.append(FLAG_NO_READABLE_WEBSITE)
    nrw_note = ("No readable website (%s: %s). This Item can only be checked "
                "on the firm's own site, so it fails and earns 0 points (Spec "
                "v2.14 s.5)." % (reason, access_reason_text(reason))) if nrw else ""

    # --- Scored Items, in Spec s.6 order -----------------------------------
    item_rows: List[Row] = []
    for item_id in ITEM_ORDER:
        seq += 1
        if nrw and item_id in WEBSITE_ONLY_ITEMS:
            row = _item(item_id, NOT_ACCESSIBLE, nrw_note, defs)
        else:
            row = ITEM_CHECKS[item_id](items_ev.get(item_id, {}) or {}, defs)
        row.seq = seq
        classify_read_gap(row, reason if nrw else None)
        if spec_version >= "2.36" and row.gap_side == GAP_AISHARC:
            row = _carried_over(row, item_id, evidence.get("carried_over") or {}, defs)
        item_rows.append(row)
    rows.extend(item_rows)

    # --- Category results: points subtotals ---------------------------------
    cat_rows, seq = _category_rows(item_rows, result, seq)
    rows.extend(cat_rows)

    # --- Ranking Suggestions S1-S18, then C3.2 -------------------------------
    nrw_sugg_note = ("Not checked — No readable website (%s); the suggestion "
                     "needs the firm's own site." % reason) if nrw else ""
    for sid in SUGGESTION_IDS:
        seq += 1
        if nrw and sid not in LISTING_SUGGESTION_IDS:
            row = _suggestion(sid, NOT_CHECKED, nrw_sugg_note, defs)
        else:
            row = SUGGESTION_CHECKS[sid](levers_ev.get(sid, {}) or {}, defs)
        row.seq = seq
        rows.append(row)
    section_4: List[Row] = []
    for item_id in SECTION_4_SUGGESTION_IDS:
        seq += 1
        if nrw:
            category, label = SECTION_4_SUGGESTIONS[item_id]
            row = Row(0, "Ranking Suggestion", label, NOT_CHECKED, nrw_sugg_note,
                      defs.why("item", item_id), category=category, item_id=item_id)
        else:
            row = SECTION_4_SUGGESTION_CHECKS[item_id](items_ev.get(item_id, {}) or {}, defs)
        row.seq = seq
        section_4.append(row)
        rows.append(row)
    result.section_4_suggestions = section_4

    # --- Identity not confirmed (Spec s.6.6): readable website only ---------
    if not nrw:
        ident = identity_check(evidence.get("identity") or {})
        result.identity_note = ident["note"]
        if ident["not_confirmed"]:
            result.identity_not_confirmed = True
            result.flags.append(FLAG_IDENTITY_NOT_CONFIRMED)
        if ident.get("human_review"):
            g1 = next(r for r in item_rows if r.item_id == "G1")
            g1.human_review = True
            g1.review_reason = (g1.review_reason + " " if g1.review_reason else "") \
                + ident["note"]

    result.rows = rows
    result.points_earned = sum(result.category_scores.values())
    result.total_points = result.points_earned
    if spec_version >= "2.35":
        unchecked = sum(ITEM_POINTS.get(r.item_id, 0) for r in item_rows
                        if r.gap_side == GAP_AISHARC and r.result not in PASSED_ITEM_RESULTS)
        result.points_checked = 100 - unchecked
        result.total_points = scaled_total(result.points_earned, result.points_checked)
    result.high_issues = sum(1 for r in item_rows if r.result in FAILED_ITEM_RESULTS)
    result.passed_items = sum(1 for r in item_rows if r.result in PASSED_ITEM_RESULTS)
    result.human_review = [r for r in rows if r.human_review]
    result.points_grade = grade_from_points(result.total_points)
    result.grade = result.points_grade
    caps = []
    if result.no_readable_website:
        caps.append("No readable website (%s)" % result.access_reason)
    if result.identity_not_confirmed:
        caps.append("identity not confirmed")
    if caps:
        result.grade = CAPPED_GRADE
        result.grade_cap_reason = "Grade capped at D: %s (Spec s.8); total " \
            "%d points." % ("; ".join(caps), result.total_points)
    # Strong listing (Spec v2.25 s.5): a firm with no readable website (and
    # identity not in doubt) is graded C when a confirmed Google or Yelp
    # listing shows 4.5 stars or more on 100 reviews or more.
    if spec_version >= "2.25" and result.no_readable_website:
        sl = strong_listing_check(evidence.get("strong_listing") or {}, item_rows)
        result.strong_listing = "yes" if sl["strong"] else "no"
        result.strong_listing_platform = sl.get("platform")
        if sl["strong"] and not result.identity_not_confirmed:
            result.grade = STRONG_LISTING_GRADE
            result.grade_cap_reason = (
                "No readable website (%s): graded C on a strong %s listing "
                "(4.5 stars or more on 100 reviews or more; Spec v2.25 s.5); "
                "total %d points." % (result.access_reason,
                                      PLATFORM_NAMES[sl["platform"]],
                                      result.total_points))
    # Area cap (Spec v2.15 to v2.24 s.8; retired in v2.25): C2.1 failed for
    # the searched town and ZIP. Applies only when re-scoring an older version.
    c21 = next(r for r in item_rows if r.item_id == "C2.1")
    if (spec_version in ("2.15", "2.19", "2.21") and not result.no_readable_website
            and c21.result not in PASSED_ITEM_RESULTS):
        result.area_not_confirmed = True
        result.flags.append(FLAG_AREA_NOT_CONFIRMED)
        if not caps and result.points_grade in ("A", "B"):
            result.grade = AREA_CAPPED_GRADE
            result.grade_cap_reason = (
                "Grade capped at C: Area not confirmed — %s is not named on any page "
                "of the website read (Spec v2.15 s.8); total %d points, %s on points."
                % (town_zip, result.total_points, result.points_grade))
    # Unchecked limit (Spec v2.35 s.8): more than 25 points not checked on AI Sharc's side -> unverified.
    if spec_version >= "2.35" and 100 - result.points_checked > UNCHECKED_LIMIT and not result.unverified:
        result.unverified = True
        result.unverified_reason = UNCHECKED_REASON
        result.grade = ""
        result.grade_cap_reason = ("Unverified: %d points could not be checked on AI Sharc's side "
                                   "(more than %d; Spec v2.35 s.8); no grade until a re-check."
                                   % (100 - result.points_checked, UNCHECKED_LIMIT))
    _reconcile(result, item_rows)
    return result


def scaled_total(earned: int, checked: int) -> int:
    """Spec v2.35 s.8: points earned scaled to 100 over the points checked, rounded half up."""
    if checked >= 100:
        return earned
    if checked <= 0:
        return 0
    return (earned * 200 + checked) // (2 * checked)


def _reconcile(result: AuditResult, item_rows: List[Row]) -> None:
    """Spec s.13 reconciliation: 51 rows = 7 Category results + 26 Items +
    18 Ranking Suggestions; points reconcile against the allocation."""
    rows = result.rows
    assert len(rows) == ROWS_TOTAL, "expected %d rows, got %d" % (ROWS_TOTAL, len(rows))
    assert len(item_rows) == ITEM_ROWS
    assert len(result.category_results) == CATEGORY_ROWS
    assert len([r for r in rows if r.row_type == "Ranking Suggestion"]) == SUGGESTION_ROWS
    assert result.grade in ("", "A", "B", "C", "D"), result.grade
    assert sum(r.points for r in item_rows) == sum(result.category_scores.values())
    assert sum(ITEM_POINTS.values()) == 100, "allocation must total 100"


def percentile_rank(rank: int, eligible_count: int) -> int:
    """Percentile = share of eligible firms below this firm, rounded up
    (Spec s.8). Rank counts down from the top: rank 30 of 80 -> 63rd."""
    if eligible_count <= 1:
        return 100
    below = eligible_count - rank
    return math.ceil(below / eligible_count * 100)


def top_percent(rank: int, eligible_count: int) -> int:
    """Top percent = eligible rank / eligible firm count, rounded up (Spec s.8)."""
    return math.ceil(rank / eligible_count * 100)


_HERE = os.path.dirname(os.path.abspath(__file__))
AUDIT_DEFINITIONS_PATH = os.path.join(_HERE, "definitions-v2.25.json")
LEGACY_DEFINITIONS_PATH = os.path.join(_HERE, "definitions.json")


def load_audit_definitions(path: Optional[str] = None) -> Definitions:
    """The Spec v2.25 definitions for the scored audit (26 Items, C3.2,
    S1-S13): pass criteria and Observed rules for the why-it-matters text."""
    return Definitions.load(path or AUDIT_DEFINITIONS_PATH)


def load_definitions(path: Optional[str] = None) -> Definitions:
    """The legacy definition set (definitions.json: 21 Items, the six
    former Gates, S1-S6). Kept for the agent-observation scorer
    (agent/scorer.py, run_agent.py), whose 36-row observation set follows
    the Observation Design, and for the legacy loader load_run.py. The
    scored audit uses load_audit_definitions()."""
    return Definitions.load(path or LEGACY_DEFINITIONS_PATH)
