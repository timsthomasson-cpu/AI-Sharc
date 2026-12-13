"""Bot-check pages are a block, not the firm's page (12 Dec 2026: SiteGround
"One moment, please..." on 7 sites read a third time that day)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aisharc_harness.evidence import fetchers as F  # noqa: E402
import run_audit  # noqa: E402

SITEGROUND = ('<html><head><title>One moment, please...</title></head><body>'
              '<div>Please wait while your request is being verified...</div>'
              '<script src="/.well-known/sgcaptcha/?r=%2F"></script></body></html>')
CLOUDFLARE = '<html><head><title>Just a moment...</title></head><body><div id="cf-chl-widget"></div></body></html>'
REAL = ('<html><head><title>Texas Strong Mechanical | AC Repair</title></head><body>'
        + '<p>We repair and install air conditioners across Houston.</p>' * 30 + '</body></html>')


def test_challenge_pages_detected():
    assert F.is_challenge_page(SITEGROUND)
    assert F.is_challenge_page(CLOUDFLARE)
    assert not F.is_challenge_page(REAL)
    assert not F.is_challenge_page(None)


def test_challenge_title_is_not_a_name():
    assert run_audit.is_placeholder_name("One moment, please...")
    assert run_audit.is_placeholder_name("Checking your browser")
    assert not run_audit.is_placeholder_name("Texas Strong Mechanical")


class _Resp:
    def __init__(self, text, code=200, url="https://texasstrongmechanical.com/"):
        self.text, self.status_code, self.url = text, code, url


def test_fetch_url_treats_challenge_as_blocked(monkeypatch):
    monkeypatch.setattr(F.requests, "get", lambda *a, **k: _Resp(SITEGROUND))
    monkeypatch.setattr(F, "_second_network", lambda url, failure: None)
    ev = F.fetch_url("https://texasstrongmechanical.com/")
    assert not ev.accessible and ev.reason.startswith("[BLOCKED] bot-check page")
    monkeypatch.setattr(F.requests, "get", lambda *a, **k: _Resp(REAL))
    assert F.fetch_url("https://texasstrongmechanical.com/").accessible
