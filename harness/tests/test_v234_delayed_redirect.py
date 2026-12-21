"""Harness fix (Tim 2026-12-20): a page that moves visitors to another address after a pause is read where it ends up
(Brush Mechanical's old domain sends visitors to a clothing shop after a delay)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from aisharc_harness.evidence import fetchers as F  # noqa: E402
from aisharc_harness.evidence.fetchers import Evidence  # noqa: E402


def test_pending_redirect_delay_forms():
    assert F.pending_redirect_delay('<meta http-equiv="refresh" content="5; url=https://shop.example/">') == 5
    assert F.pending_redirect_delay("<meta content='3;URL=https://x.example' http-equiv='refresh'>") == 3
    assert F.pending_redirect_delay(
        "<script>setTimeout(function(){ window.location.href = 'https://www.zaful.com/?lkid=1'; }, 4000);</script>") == 4
    assert F.pending_redirect_delay("<script>location.replace('https://x.example/')</script>") == 0
    assert F.pending_redirect_delay('<meta http-equiv="refresh" content="60; url=https://x.example/">') == F.MAX_REDIRECT_WAIT_S
    assert F.pending_redirect_delay("<p>Call us at 713-937-9027</p><script>var a = 1;</script>") is None
    assert F.pending_redirect_delay("<script>setTimeout(function(){ showBanner(); }, 3000)</script>") is None
    assert F.pending_redirect_delay(None) is None


def test_fetch_website_follows_a_delayed_move(monkeypatch):
    start = ("<html><body><h1>Brush Mechanical</h1><p>Loading…</p>"
             "<script>setTimeout(function(){window.location='https://www.zaful.com/?lkid=1'}, 5000)</script></body></html>")
    shop = "<html><body><h1>Women and Men's Fashion Clothing sale</h1></body></html>"
    calls = {}
    monkeypatch.setattr(F, "fetch_url", lambda u: Evidence("website-initial-html", u, "2026-12-21", exact=start))

    def fake_rendered(u, *a, **k):
        calls["rendered"] = u
        return Evidence("website-rendered", "https://www.zaful.com/?lkid=1", "2026-12-21", exact=shop)
    monkeypatch.setattr(F, "fetch_rendered", fake_rendered)
    out = F.fetch_website("http://brushmechanical.com/")
    assert calls["rendered"] == "http://brushmechanical.com/"
    assert out["rendered"].source_url.startswith("https://www.zaful.com")
    assert "Fashion" in out["text"] and "Brush" not in out["text"]


def test_fetch_website_without_a_move_skips_the_render(monkeypatch):
    page = "<html><body><h1>Brush Mechanical</h1><p>Call 713-937-9027</p></body></html>"
    monkeypatch.setattr(F, "fetch_url", lambda u: Evidence("website-initial-html", u, "2026-12-21", exact=page))

    def boom(*a, **k):
        raise AssertionError("rendered read not needed")
    monkeypatch.setattr(F, "fetch_rendered", boom)
    out = F.fetch_website("http://brushmechanical.com/")
    assert out["rendered_not_needed"] and "Brush Mechanical" in out["text"]
