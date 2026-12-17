"""Google Places API reader (Spec v2.14 s.4, s.6.1, s.6.3, s.13): place-ID
acceptance, the no-key / failed-call path, the closed-status check, and the
storage rule (only the place ID, the per-Item result, the Maps link and
checked_at are written; Google's wording and figures never are). Every
Places call is mocked; no live call is made."""
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tests"))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "loader"))

import run_audit  # noqa: E402
from aisharc_harness.evidence import google_places as GP  # noqa: E402
from aisharc_harness.rules.engine import score_audit  # noqa: E402
from test_run_audit_v214 import DEFS, FIRM, _items, _patch  # noqa: E402

KEY = "test-key-not-real-0000"
PLACE_ID = "ChIJtestPlace000001"

# Distinctive Google values: none of them may appear in any written file.
GOOGLE_NAME = "EXAMPLE HEATING & AIR, LLC"        # same firm after G1 normalisation
GOOGLE_ADDRESS = "77 Hidden Lane, Coppell, TX 75019, USA"
GOOGLE_HOURS = ["Monday: 7:01 AM – 4:59 PM", "Tuesday: 7:01 AM – 4:59 PM"]
GOOGLE_RATING = 3.9
GOOGLE_COUNT = 4187
GOOGLE_CATEGORY = "Zzzq HVAC contractor"


def _place(phone="(555) 555-0100", status="OPERATIONAL", **over):
    p = {"id": PLACE_ID, "displayName": {"text": GOOGLE_NAME},
         "nationalPhoneNumber": phone, "websiteUri": "https://www.example-heating.test/",
         "formattedAddress": GOOGLE_ADDRESS,
         "regularOpeningHours": {"periods": [
             {"open": {"day": 1, "hour": 7, "minute": 1}, "close": {"day": 1, "hour": 16, "minute": 59}},
             {"open": {"day": 2, "hour": 7, "minute": 1}, "close": {"day": 2, "hour": 16, "minute": 59}}],
             "weekdayDescriptions": GOOGLE_HOURS},
         "primaryType": "hvac_contractor",
         "primaryTypeDisplayName": {"text": GOOGLE_CATEGORY},
         "types": ["hvac_contractor", "point_of_interest"],
         "rating": GOOGLE_RATING, "userRatingCount": GOOGLE_COUNT,
         "businessStatus": status}
    p.update(over)
    return p


def _mock_places(monkeypatch, details=None, search=None, calls=None, fail=None):
    def request(method, url, headers, json_body=None):
        assert headers["X-Goog-Api-Key"] == KEY and KEY not in url
        if calls is not None:
            calls.append((method, url, json_body))
        if fail:
            return fail
        if method == "POST":
            return 200, {"places": search if search is not None else []}, ""
        return (200, details, "") if details is not None else (404, {}, "")
    monkeypatch.setattr(GP, "_request", request)
    monkeypatch.setenv(GP.API_KEY_ENV, KEY)


# --- place-ID acceptance (Spec s.13) ---------------------------------------

def test_classify_accepts_only_phone_or_website_match():
    other = {"id": "other", "displayName": {"text": "Example Heating & Air"},
             "formattedAddress": "1 Elm St, Coppell, TX", "nationalPhoneNumber": "(555) 555-9999"}
    by_phone = {"id": "p1", "displayName": {"text": "Somebody"}, "nationalPhoneNumber": "555-555-0100"}
    by_site = {"id": "p2", "displayName": {"text": "Somebody"}, "websiteUri": "http://example-heating.test/x"}
    c = GP.classify_candidates([other, by_phone], "Example Heating & Air", "Coppell",
                               ["(555) 555-0100"], [])
    assert (c["outcome"], c["place_id"], c["by"]) == ("accepted", "p1", "phone")
    c = GP.classify_candidates([by_site], "X", "Coppell", [], ["https://www.example-heating.test/"])
    assert (c["outcome"], c["place_id"], c["by"]) == ("accepted", "p2", "website")
    # v2.27: an exact name in the firm's town (no street address on record)
    # is the firm's listing with another phone; never a review item.
    c = GP.classify_candidates([other], "Example Heating & Air", "Coppell", ["(555) 555-0100"], [])
    assert c["outcome"] == "name and address" and c["place_id"] == "other"
    # With a street address on record the street must match.
    c = GP.classify_candidates([other], "Example Heating & Air", "Coppell", ["(555) 555-0100"], [],
                               street="9 Oak Ave")
    assert c["outcome"] == "name only" and c["place_id"] is None
    # Several phone matches are settled (v2.27), here as duplicates.
    c = GP.classify_candidates([by_phone, dict(by_site, nationalPhoneNumber="5555550100")],
                               "X", "Coppell", ["(555) 555-0100"], [])
    assert c["outcome"] == "accepted" and c["place_id"] in ("p1", "p2") and len(c["others"]) == 1
    assert GP.classify_candidates([], "X", "Coppell", [], [])["outcome"] == "no results"
    # A shared host (Facebook) never matches on host alone.
    assert GP.norm_website("https://facebook.com/") is None
    assert GP.norm_website("https://www.facebook.com/examplehvac/") == "facebook.com/examplehvac"


def test_no_key_means_not_checked_and_no_call():
    read = GP.read_google_listing("Example", "Coppell", None, [], [])   # conftest: no key, no network
    assert read.status == "not_checked" and GP.API_KEY_ENV in read.reason
    assert read.stored()["place_id"] is None


def test_recorded_place_id_is_used_never_searched(monkeypatch):
    calls = []
    _mock_places(monkeypatch, details=_place(), calls=calls)
    read = GP.read_google_listing("Example", "Coppell", PLACE_ID, ["(555) 999-0000"], [])
    assert read.found and read.place_id == PLACE_ID and read.place_id_source == "recorded"
    assert [c[0] for c in calls] == ["GET"]          # no text search
    assert read.maps_url == "https://www.google.com/maps/place/?q=place_id:" + PLACE_ID
    assert read.business_status == "open"


def test_failed_call_is_not_checked_and_hides_the_key(monkeypatch):
    _mock_places(monkeypatch, fail=(None, None, "request failed (ConnectionError)"))
    read = GP.read_google_listing("Example", "Coppell", PLACE_ID, [], [])
    assert read.status == "not_checked" and KEY not in json.dumps(read.stored())
    _mock_places(monkeypatch, fail=(403, {"error": {"message": "API key not valid"}}, ""))
    read = GP.read_google_listing("Example", "Coppell", None, [], [])
    assert read.status == "not_checked" and "HTTP 403" in read.reason


def test_text_search_reresolved_with_website_phones(monkeypatch):
    """The closed-status check searches with the firm record only; the
    audit re-classifies the same results with the website's phones."""
    calls = []
    _mock_places(monkeypatch, details=_place(), calls=calls,
                 search=[{"id": PLACE_ID, "displayName": {"text": "Different Name"},
                          "nationalPhoneNumber": "(555) 555-0100"}])
    first = GP.read_google_listing("Example Heating & Air", "Coppell", None, [], [])
    assert first.status == "absent" and "NO-GOOGLE-MATCH" in first.reason
    again = GP.reresolve(first, "Example Heating & Air", "Coppell", ["555-555-0100"], [])
    assert again.found and again.place_id_source == "text search: phone match"
    assert [c[0] for c in calls] == ["POST", "GET"]   # one search, one details call


def _mock_two_searches(monkeypatch, by_query, details, calls):
    """POST answers depend on the text query (name search vs phone search)."""
    def request(method, url, headers, json_body=None):
        calls.append((method, (json_body or {}).get("textQuery")))
        if method == "POST":
            return 200, {"places": by_query.get(json_body["textQuery"], [])}, ""
        return 200, details, ""
    monkeypatch.setattr(GP, "_request", request)
    monkeypatch.setenv(GP.API_KEY_ENV, KEY)


def test_phone_search_finds_listing_the_name_search_missed(monkeypatch):
    """Spec v2.20 s.13 (proposed): no match on the name search -> the firm's
    phone is searched; a result matching that phone is accepted."""
    calls = []
    other = {"id": "ChIJother", "displayName": {"text": "Someone Else"},
             "nationalPhoneNumber": "(555) 000-1111"}
    _mock_two_searches(monkeypatch, {
        "Example Heating & Air, Coppell, TX": [other],
        "(555) 555-0100": [{"id": PLACE_ID, "displayName": {"text": "Example Heating"},
                            "nationalPhoneNumber": "(555) 555-0100"}]},
        _place(), calls)
    read = GP.read_google_listing("Example Heating & Air", "Coppell", None, ["555.555.0100"], [])
    assert read.found and read.place_id == PLACE_ID
    assert read.place_id_source == "text search: phone match"
    assert "phone search: (555) 555-0100" in read.search
    assert [c[0] for c in calls] == ["POST", "POST", "GET"]


def test_phone_search_after_zero_results_and_in_reresolve(monkeypatch):
    calls = []
    _mock_two_searches(monkeypatch, {
        "(555) 555-0100": [{"id": PLACE_ID, "nationalPhoneNumber": "(555) 555-0100"}]},
        _place(), calls)
    first = GP.read_google_listing("Example", "Coppell", None, [], [])
    assert first.status == "absent"
    again = GP.reresolve(first, "Example", "Coppell", ["(555) 555-0100"], [])
    assert again.found and again.place_id == PLACE_ID
    # The same phone is not searched twice.
    third = GP.reresolve(again, "Example", "Coppell", ["(555) 555-0100"], [])
    assert third is again
    assert [c[0] for c in calls] == ["POST", "POST", "GET"]


def test_several_matches_settled_not_searched_further(monkeypatch):
    calls = []
    two = [{"id": "ChIJa", "displayName": {"text": "Other"}, "nationalPhoneNumber": "(555) 555-0100",
            "userRatingCount": 3},
           {"id": "ChIJb", "displayName": {"text": "Example"}, "nationalPhoneNumber": "(555) 555-0100",
            "userRatingCount": 1}]
    _mock_two_searches(monkeypatch, {"Example, Coppell, TX": two}, _place(), calls)
    read = GP.read_google_listing("Example", "Coppell", None, ["(555) 555-0100"], [])
    assert read.found and read.place_id == "ChIJb" and "settled by name" in read.place_id_source
    assert [c[0] for c in calls] == ["POST", "GET"]


def test_several_matches_city_then_most_reviews():
    a = {"id": "A", "displayName": {"text": "Chain"}, "nationalPhoneNumber": "(555) 555-0100",
         "formattedAddress": "9 Congress Ave, Austin, TX", "userRatingCount": 900}
    b = {"id": "B", "displayName": {"text": "Chain"}, "nationalPhoneNumber": "(555) 555-0100",
         "formattedAddress": "1 Main St, Houston, TX", "userRatingCount": 10}
    c = {"id": "C", "displayName": {"text": "Chain"}, "nationalPhoneNumber": "(555) 555-0100",
         "formattedAddress": "2 Elm St, Houston, TX", "userRatingCount": 50}
    out = GP.classify_candidates([a, b], "Chain", "Houston", ["(555) 555-0100"], [])
    assert out["place_id"] == "B" and "address" in out["by"]
    out = GP.classify_candidates([a, b, c], "Chain", "Houston", ["(555) 555-0100"], [])
    assert out["place_id"] == "C" and out["others"] == ["B"]


def test_name_and_street_close_name(monkeypatch):
    p = {"id": "N", "displayName": {"text": "Example Heating and Air Houston"},
         "formattedAddress": "4719 Strack Rd, Houston, TX 77069", "nationalPhoneNumber": "(555) 555-0999"}
    c = GP.classify_candidates([p], "Example Heating & Air, LLC", "Houston", ["(555) 555-0100"], [],
                               street="4719 Strack Rd Suite E")
    assert c["outcome"] == "name and address" and c["place_id"] == "N"
    look = dict(p, displayName={"text": "Example Plumbing"})
    c = GP.classify_candidates([look], "Example Heating & Air", "Houston", ["(555) 555-0100"], [],
                               street="4719 Strack Rd")
    assert c["outcome"] == "no match"


def test_name_and_address_read_flags_phone_differs(monkeypatch):
    calls = []
    p = {"id": "N", "displayName": {"text": "Example"}, "formattedAddress": "1 Elm St, Coppell, TX",
         "nationalPhoneNumber": "(555) 555-0999"}
    _mock_two_searches(monkeypatch, {"Example, Coppell, TX": [p]}, _place(), calls)
    read = GP.read_google_listing("Example", "Coppell", None, ["(555) 555-0100"], [])
    assert read.found and read.phone_differs and "not set on this match" in read.place_id_source


def test_website_matches_on_the_registrable_domain():
    places = [{"id": "ChIJsub", "websiteUri": "https://houston.example-heating.test/ac-repair"}]
    cls = GP.classify_candidates(places, "Example", "Houston", [], ["https://www.example-heating.test/"])
    assert cls["outcome"] == "accepted" and cls["by"] == "website"
    # A shared host never matches on its domain alone.
    fb = [{"id": "ChIJfb", "websiteUri": "https://www.facebook.com/otherfirm"}]
    cls = GP.classify_candidates(fb, "Example", "Houston", [], ["https://facebook.com/examplefirm"])
    assert cls["outcome"] != "accepted"
    assert GP.phone_query("713.555.0100") == "(713) 555-0100" and GP.phone_query("555") is None


# --- the runner: Items scored from Google, nothing of Google's written -----

def _written(tmp_path):
    out = []
    for root, _d, files in os.walk(tmp_path):
        for f in files:
            if f.endswith(".json"):
                out.append(open(os.path.join(root, f), encoding="utf-8").read())
    return "\n".join(out)


def test_build_evidence_scores_google_items_and_stores_no_google_content(monkeypatch, tmp_path):
    _patch(monkeypatch)
    _mock_places(monkeypatch, details=_place())
    firm = dict(FIRM, google_place_id=PLACE_ID)
    evidence, source_map, notes, pages, listing, gy = run_audit.build_evidence(firm, {}, "2026-11-28")
    result = score_audit(firm["name"], run_audit.QUERY, run_audit.TOWN_ZIP, "2026-11-28", evidence, DEFS)
    it = _items(result)
    assert it["G6.1"].result == "Pass", it["G6.1"].evidence
    assert it["C1.1"].result == "Pass", it["C1.1"].evidence           # Meta and Google
    s18 = next(r for r in result.rows if r.lever_id == "rating_consistency")
    assert s18.code == "S18" and s18.result == "Observed", s18.evidence  # 4.7 vs Google's figure
    assert it["C1.4"].result == "Pass"
    assert it["C6.1"].result == "Pass", it["C6.1"].evidence
    assert it["G1"].result == "Pass", it["G1"].evidence
    assert "google: name matches" in it["G1"].evidence
    assert PLACE_ID in it["G6.1"].evidence and "maps/place" in it["G6.1"].evidence

    out_dir = tmp_path / "runs" / firm["firm_id"]
    delivery = run_audit.check_delivery(pages, firm, "2026-11-28")
    run_audit.write_firm_outputs(str(out_dir), firm, {}, result, source_map, notes, DEFS,
                                 pages, listing, gy, str(tmp_path / "runs"), delivery)
    data = json.load(open(run_audit.find_output_file(str(out_dir), "audit-data")))
    g = data["run"]["google_listing"]
    assert g["place_id"] == PLACE_ID and g["maps_url"].endswith(PLACE_ID)
    assert g["checked_at"] and g["place_id_source"] == "recorded"
    assert g["field_results"]["phone"] == "matched" and g["field_results"]["name"] == "matched"
    assert g["field_results"]["review_count"] == "100 or more"
    assert g["item_results"]["G6.1"] == "Pass" and set(g["item_results"]) >= {"C5.1", "C6.1", "G1"}
    assert data["run"]["google_place_id"] == PLACE_ID
    written = _written(tmp_path)
    for value in [GOOGLE_NAME, GOOGLE_ADDRESS, "77 Hidden Lane", GOOGLE_CATEGORY, "Zzzq",
                  str(GOOGLE_COUNT), str(GOOGLE_RATING), "7:01", KEY] + GOOGLE_HOURS:
        assert value not in written, value
    import build_bundle
    res = build_bundle.main(str(tmp_path / "runs"), str(tmp_path / "bundle.json"))
    assert res["rejected"] == [], res["rejected"]


def test_google_hours_pass_c51_when_website_has_none(monkeypatch):
    _patch(monkeypatch, listing=False)
    _mock_places(monkeypatch, details=_place())
    monkeypatch.setattr(run_audit, "scan_text", _no_hours(run_audit.scan_text))
    firm = dict(FIRM, google_place_id=PLACE_ID, meta_place_id=None)
    evidence, *_ = run_audit.build_evidence(firm, {}, "2026-11-28")
    result = score_audit(firm["name"], run_audit.QUERY, run_audit.TOWN_ZIP, "2026-11-28", evidence, DEFS)
    row = _items(result)["C5.1"]
    assert row.result == "Pass" and "Google listing" in row.evidence and "7:01" not in row.evidence


def _no_hours(scan):
    def wrapped(text):
        out = scan(text)
        out["hours_day_by_day"] = False
        out["hours_text"] = None
        return out
    return wrapped


def test_google_phone_differs_fails_without_writing_it(monkeypatch):
    # Spec v2.21: the listing's website is someone else's, so a phone difference fails G6.1.
    _patch(monkeypatch)
    _mock_places(monkeypatch, details=_place(phone="(555) 555-7777",
                                             websiteUri="https://other-firm.test/"))
    firm = dict(FIRM, google_place_id=PLACE_ID)
    evidence, *_ = run_audit.build_evidence(firm, {}, "2026-11-28")
    result = score_audit(firm["name"], run_audit.QUERY, run_audit.TOWN_ZIP, "2026-11-28", evidence, DEFS)
    it = _items(result)
    assert it["G6.1"].result == "Missing" and "phone" in it["G6.1"].evidence
    assert it["C6.1"].result == "Missing"
    for r in result.rows:
        assert "7777" not in r.evidence and "555-7777" not in r.evidence


def test_google_phone_only_differs_is_a_warning(monkeypatch):
    # Spec v2.21 s.6.3 (Tim, 2026-12-12): name, category and website match, only the phone differs.
    _patch(monkeypatch)
    _mock_places(monkeypatch, details=_place(phone="(555) 555-7777"))
    firm = dict(FIRM, google_place_id=PLACE_ID)
    evidence, *_ = run_audit.build_evidence(firm, {}, "2026-11-28")
    result = score_audit(firm["name"], run_audit.QUERY, run_audit.TOWN_ZIP, "2026-11-28", evidence, DEFS)
    it = _items(result)
    assert it["G6.1"].result == "Pass with warning" and "Use the same number" in it["G6.1"].evidence
    assert it["G6.1"].points == 1
    assert it["C6.1"].result == "Missing"
    for r in result.rows:
        assert "7777" not in r.evidence and "555-7777" not in r.evidence


def test_several_matches_tie_break_on_phone_and_website():
    a = {"id": "A", "displayName": {"text": "X"}, "nationalPhoneNumber": "(555) 555-0100",
         "websiteUri": "https://www.example-heating.test/"}
    b = {"id": "B", "displayName": {"text": "X"}, "nationalPhoneNumber": "(555) 555-0100",
         "websiteUri": "https://elsewhere.test/"}
    c = {"id": "C", "displayName": {"text": "X"}, "nationalPhoneNumber": "(555) 555-0999",
         "websiteUri": "https://www.example-heating.test/"}
    out = GP.classify_candidates([a, b, c], "X", "Houston", ["(555) 555-0100"],
                                 ["https://example-heating.test"])
    assert out["outcome"] == "accepted" and out["place_id"] == "A"
    out = GP.classify_candidates([b, c], "X", "Houston", ["(555) 555-0100"],
                                 ["https://example-heating.test"])
    assert out["outcome"] == "accepted" and out["others"]   # v2.27: settled, no review


def test_without_key_google_items_stay_not_confirmed(monkeypatch):
    _patch(monkeypatch)
    evidence, *_ = run_audit.build_evidence(FIRM, {}, "2026-11-28")
    result = score_audit(FIRM["name"], run_audit.QUERY, run_audit.TOWN_ZIP, "2026-11-28", evidence, DEFS)
    it = _items(result)
    assert it["G6.1"].result == "Not accessible"
    assert it["C1.1"].result == "Pass with warning"     # Meta only, Google Not accessible


def test_search_with_zero_results_is_missing(monkeypatch):
    _patch(monkeypatch)
    _mock_places(monkeypatch, search=[])
    evidence, *_ = run_audit.build_evidence(FIRM, {}, "2026-11-28")
    result = score_audit(FIRM["name"], run_audit.QUERY, run_audit.TOWN_ZIP, "2026-11-28", evidence, DEFS)
    assert _items(result)["G6.1"].result == "Missing"


# --- closed-status check (Spec v2.13 s.5, s.13) ----------------------------

def test_google_closed_status(monkeypatch):
    firm = {"firm_id": "g", "name": "G AC", "meta_place_id": None, "google_place_id": PLACE_ID}
    monkeypatch.setattr(run_audit, "fetch_listing", lambda pid, notes, sweep=None: None)
    _mock_places(monkeypatch, details=_place(status="CLOSED_PERMANENTLY"))
    st = run_audit.closure_check(firm)
    assert st["firm_status"] == "permanently closed" and PLACE_ID in st["source"]
    # Meta open, Google temporarily closed: sources disagree -> not closed, review queue.
    run_audit._GOOGLE_READS.clear()
    _mock_places(monkeypatch, details=_place(status="CLOSED_TEMPORARILY"))
    monkeypatch.setattr(run_audit, "fetch_listing", lambda pid, notes, sweep=None: {
        "is_permanently_closed": False, "is_temporarily_closed": False})
    assert run_audit.closure_check(dict(firm, meta_place_id="9")) is None
    assert run_audit._CLOSURE_REVIEW[-1]["firm_id"] == "g"
    # Google open: never marks the firm closed.
    run_audit._GOOGLE_READS.clear()
    _mock_places(monkeypatch, details=_place())
    assert run_audit.closure_check(firm) is None


def test_google_name_matches_firm_list_name_when_site_title_differs(monkeypatch):
    # Spec v2.21 s.6.3 (Tim, 2026-12-12): the firm list's name also counts for G6.1.
    _patch(monkeypatch)
    _mock_places(monkeypatch, details=_place())
    monkeypatch.setattr(run_audit, "site_name_from_html",
                        lambda html, url, firm_name: ("Best AC Deals Houston", "title"))
    firm = dict(FIRM, google_place_id=PLACE_ID)
    evidence, *_ = run_audit.build_evidence(firm, {}, "2026-11-28")
    result = score_audit(firm["name"], run_audit.QUERY, run_audit.TOWN_ZIP, "2026-11-28", evidence, DEFS)
    assert _items(result)["G6.1"].result == "Pass"
