"""Second-network reads (2026-12-09): a site that does not answer the audit
server is DEAD only when its domain does not resolve; otherwise a read from
Tim's computer decides, and without one the audit is unverified
(NO-RESPONSE). Parked pages are detected from the page read."""
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import run_audit  # noqa: E402
from aisharc_harness.evidence import fetchers as FE  # noqa: E402
from aisharc_harness.evidence import second_network as SN  # noqa: E402
from aisharc_harness.rules import engine as E  # noqa: E402

URL = "https://www.example-hvac.test/"


def _timeout(*a, **k):
    raise requests.exceptions.Timeout("timed out")


def _reads(monkeypatch, rows):
    SN.clear_cache()
    monkeypatch.setattr(SN, "_query", lambda host: rows)


def test_norm_url():
    assert SN.norm_url("https://www.Example-HVAC.test/") == SN.norm_url("http://example-hvac.test")
    assert SN.host_of("https://www.example-hvac.test/about") == "example-hvac.test"


def test_no_answer_domain_missing_is_dead(monkeypatch):
    monkeypatch.setattr(FE.requests, "get", _timeout)
    monkeypatch.setattr(FE, "_domain_resolves", lambda u: False)
    ev = FE.fetch_url(URL)
    assert ev.reason.startswith("[DEAD]") and "does not resolve" in ev.reason


def test_no_answer_domain_resolves_is_no_response(monkeypatch):
    monkeypatch.setattr(FE.requests, "get", _timeout)
    monkeypatch.setattr(FE, "_domain_resolves", lambda u: True)
    _reads(monkeypatch, [])
    ev = FE.fetch_url(URL)
    assert ev.reason.startswith("[NO-RESPONSE]")


def test_pc_read_replaces_failed_fetch(monkeypatch):
    monkeypatch.setattr(FE.requests, "get", _timeout)
    monkeypatch.setattr(FE, "_domain_resolves", lambda u: True)
    _reads(monkeypatch, [{"requested_url": "https://example-hvac.test", "final_url": URL, "http_status": 200,
                          "error_code": None, "html": "<html><body>Example HVAC</body></html>", "date": "2026-12-09"}])
    ev = FE.fetch_url(URL)
    assert ev.accessible and ev.method == "website-pc-playwright" and "Example HVAC" in ev.exact


def test_pc_read_also_no_answer_is_dead(monkeypatch):
    monkeypatch.setattr(FE.requests, "get", _timeout)
    monkeypatch.setattr(FE, "_domain_resolves", lambda u: True)
    _reads(monkeypatch, [{"requested_url": URL, "final_url": "", "http_status": None, "error_code": "DEAD",
                          "error_text": "ERR_CONNECTION_TIMED_OUT", "html": None, "date": "2026-12-09"}])
    ev = FE.fetch_url(URL)
    assert ev.reason.startswith("[DEAD]") and "second network" in ev.reason


def test_blocked_uses_pc_read(monkeypatch):
    class R:
        status_code = 403
        url = URL
        text = ""
    monkeypatch.setattr(FE.requests, "get", lambda *a, **k: R())
    _reads(monkeypatch, [{"requested_url": URL, "final_url": URL, "http_status": 200, "error_code": None,
                          "html": "<p>ok</p>", "date": "2026-12-09"}])
    assert FE.fetch_url(URL).accessible


def test_no_response_is_unverified_not_capped():
    out = E.website_access({"has_website": True, "unreadable": True, "readable": False,
                            "reason": "NO-RESPONSE", "rendered_failed": True, "rendered_reason": ""})
    assert out == ("unverified", "NO-RESPONSE")


def test_parked_detection():
    assert run_audit.is_parked_page("This domain may be for sale. Buy this domain.", "https://x.test/")
    assert run_audit.is_parked_page("Related links", "https://www.airstream-acservice.com/lander")
    assert not run_audit.is_parked_page("Full HVAC website " * 200 + "buy this domain", "https://x.test/")
    assert not run_audit.is_parked_page("Call us for AC repair in Houston.", "https://x.test/")
