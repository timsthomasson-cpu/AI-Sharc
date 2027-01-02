# AI Sharc — page-analytics tests: pixel, dedupe, leave pings, app middleware,
# admin metrics report, and visitor linkage to a submission.
import app.tracking as tracking
import tests.helpers as helpers
from app.models import AuditRequest, PageView


def _sf():
    return helpers._STATE["session_factory"]


def _rows():
    db = _sf()()
    try:
        return db.query(PageView).order_by(PageView.id).all()
    finally:
        db.close()


def test_pixel_logs_view_and_sets_cookies(client, monkeypatch):
    monkeypatch.setattr(tracking, "SessionLocal", _sf())
    r = client.get("/t.gif?p=/pricing.html")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/gif")
    assert "as_vid" in client.cookies
    rows = _rows()
    assert len(rows) == 1
    assert rows[0].path == "/pricing.html" and rows[0].host == "site"
    assert rows[0].event == "view"


def test_pixel_dedupes_repeat_view_within_window(client, monkeypatch):
    monkeypatch.setattr(tracking, "SessionLocal", _sf())
    client.get("/t.gif?p=/index.html")
    client.get("/t.gif?p=/index.html&j=1&r=https://www.google.com/")
    rows = _rows()
    assert len(rows) == 1                       # merged, not doubled
    assert rows[0].referrer == "https://www.google.com/"  # referrer merged in


def test_leave_ping_records_duration(client, monkeypatch):
    monkeypatch.setattr(tracking, "SessionLocal", _sf())
    client.get("/t.gif?p=/index.html")
    client.get("/t.gif?p=/index.html&ev=leave&d=42000")
    rows = _rows()
    assert len(rows) == 2
    leave = [r for r in rows if r.event == "leave"][0]
    assert leave.duration_ms == 42000


def test_pixel_captures_utm(client, monkeypatch):
    monkeypatch.setattr(tracking, "SessionLocal", _sf())
    client.get("/t.gif?p=/texas-hvac-contractor.html&utm_source=linkedin&utm_medium=social"
               "&utm_campaign=launch")
    row = [r for r in _rows() if r.event == "view"][0]
    assert row.utm_source == "linkedin" and row.utm_medium == "social"
    assert row.utm_campaign == "launch"


def test_middleware_logs_app_page_view(client, monkeypatch):
    monkeypatch.setattr(tracking, "SessionLocal", _sf())
    r = client.get("/")
    assert r.status_code == 200
    rows = [x for x in _rows() if x.host == "app"]
    assert len(rows) >= 1
    assert rows[0].path == "/" and rows[0].event == "view"


def test_submission_links_visitor_id(client, monkeypatch):
    monkeypatch.setattr(tracking, "SessionLocal", _sf())
    client.get("/t.gif?p=/index.html")         # sets as_vid cookie
    vid = client.cookies.get("as_vid")
    r = client.post("/get-audited",
                    data={"url": "https://acme-hvac.example.com",
                          "email": "owner@acme-hvac.example.com"},
                    follow_redirects=False)
    assert r.status_code == 200
    db = _sf()()
    try:
        req = db.query(AuditRequest).order_by(AuditRequest.id.desc()).first()
        assert req.visitor_id == vid
    finally:
        db.close()


def test_admin_metrics_requires_token(client):
    r = client.get("/admin/metrics")
    assert r.status_code == 404
    r2 = client.get("/admin/metrics?token=wrong")
    assert r2.status_code == 404


def test_admin_metrics_renders_sessions(client, monkeypatch):
    monkeypatch.setattr(tracking, "SessionLocal", _sf())
    from app.config import settings
    monkeypatch.setattr(settings, "admin_token", "test-admin-token")
    client.get("/t.gif?p=/index.html&r=https://www.google.com/")
    client.get("/t.gif?p=/pricing.html")
    r = client.get("/admin/metrics?token=test-admin-token")
    assert r.status_code == 200
    assert "/index.html" in r.text and "google.com" in r.text
    assert "/pricing.html" in r.text
