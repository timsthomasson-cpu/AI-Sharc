# AI Sharc — first-party page analytics.
# One row per page view (and one leave ping with the time on page) in page_views.
# App pages are logged server-side by middleware; the static marketing pages
# (GitHub Pages) report through a 1x1 pixel (works with no JS) plus a small
# optional script that adds the referrer, UTM tags and the time on page.
# No third-party analytics, no cross-site tracking; visitor/session ids are
# first-party cookies on app.aisharc.com only.
from urllib.parse import urlsplit, urlunsplit, parse_qs

from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import PageView, utcnow

VISITOR_COOKIE = "as_vid"
SESSION_COOKIE = "as_sid"
VISITOR_MAX_AGE = 60 * 60 * 24 * 365     # 1 year
SESSION_IDLE_SECONDS = 60 * 30           # 30 min: new session after that idle
DEDUPE_SECONDS = 5                       # static pixel + script both fire on JS browsers

SKIP_PREFIXES = ("/assets", "/healthz", "/t.gif", "/t.js", "/admin",
                 "/robots.txt", "/sitemap.xml", "/favicon")

# 1x1 transparent GIF
_GIF = bytes.fromhex(
    "47494638396101000100800000ffffff00000021f90401000000002c00000000010001000002024401003b")

router = APIRouter()

_TJS = """(function(){try{
var u='https://app.aisharc.com/t.gif?';
var p=encodeURIComponent(location.pathname);
var q=location.search.replace(/^\\?/,'');
var i=new Image();i.src=u+'p='+p+'&j=1&r='+encodeURIComponent(document.referrer)+(q?'&'+q:'');
var t=Date.now();
window.addEventListener('pagehide',function(){
  var d=Date.now()-t;var b='p='+p+'&ev=leave&d='+d;
  if(navigator.sendBeacon){navigator.sendBeacon(u+b);}else{var x=new Image();x.src=u+b;}
});
}catch(e){}})();
"""


def _ua(request) -> str:
    return (request.headers.get("user-agent") or "")[:300]


def _ip(request) -> str:
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "")[:64]


def track_request(request: Request, response: Response) -> None:
    """Middleware hook: log an app-hosted HTML page view. Sets the visitor and
    session cookies when missing."""
    if request.method != "GET" or response.status_code != 200:
        return
    path = request.url.path or "/"
    if any(path.startswith(p) for p in SKIP_PREFIXES):
        return
    ctype = response.headers.get("content-type", "")
    if "text/html" not in ctype:
        return

    visitor = request.cookies.get(VISITOR_COOKIE)
    if not visitor:
        import secrets
        visitor = secrets.token_hex(16)
        response.set_cookie(VISITOR_COOKIE, visitor, max_age=VISITOR_MAX_AGE,
                            samesite="lax")
    session = request.cookies.get(SESSION_COOKIE)
    if not session:
        import secrets
        session = secrets.token_hex(16)
    # refreshed on every view: the cookie expires after 30 idle minutes
    response.set_cookie(SESSION_COOKIE, session, max_age=SESSION_IDLE_SECONDS,
                        samesite="lax")

    qp = request.query_params
    _insert_view(
        visitor=visitor, session=session, path=path, host="app",
        referrer=(request.headers.get("referer") or "")[:1024],
        utm_source=qp.get("utm_source", "")[:128],
        utm_medium=qp.get("utm_medium", "")[:128],
        utm_campaign=qp.get("utm_campaign", "")[:128],
        ua=_ua(request), ip=_ip(request), dedupe=False)


def _insert_view(*, visitor, session, path, host, referrer="", utm_source="",
                 utm_medium="", utm_campaign="", ua="", ip="", dedupe=False,
                 duration_ms=0, event="view"):
    """Write one PageView row. With dedupe=True, a repeat view of the same
    page by the same visitor within DEDUPE_SECONDS is merged instead (the
    static pixel and the script ping both fire in JS browsers)."""
    import datetime as _dt
    db = SessionLocal()
    try:
        if dedupe and event == "view":
            cutoff = utcnow() - _dt.timedelta(seconds=DEDUPE_SECONDS)
            row = db.scalars(select(PageView).where(
                PageView.visitor_id == visitor, PageView.path == path,
                PageView.event == "view", PageView.created_at >= cutoff
            ).order_by(PageView.id.desc())).first()
            if row is not None:
                if referrer and not row.referrer:
                    row.referrer = referrer
                if utm_source and not row.utm_source:
                    row.utm_source = utm_source
                if utm_medium and not row.utm_medium:
                    row.utm_medium = utm_medium
                if utm_campaign and not row.utm_campaign:
                    row.utm_campaign = utm_campaign
                db.commit()
                return
        db.add(PageView(visitor_id=visitor, session_id=session, path=path, host=host,
                        event=event, referrer=referrer, utm_source=utm_source,
                        utm_medium=utm_medium, utm_campaign=utm_campaign,
                        user_agent=ua, ip=ip, duration_ms=duration_ms))
        db.commit()
    finally:
        db.close()


@router.get("/t.gif")
def pixel(request: Request, p: str = "", r: str = "", ev: str = "", d: str = "",
          utm_source: str = "", utm_medium: str = "", utm_campaign: str = ""):
    """1x1 pixel / beacon endpoint for the static marketing pages."""
    path = ("/" + p.lstrip("/"))[:512] if p else "/"
    # the path may arrive URL-encoded by the script
    from urllib.parse import unquote
    path = unquote(path)
    if "?" in path:
        path = path.split("?")[0]

    visitor = request.cookies.get(VISITOR_COOKIE)
    resp = Response(content=_GIF, media_type="image/gif")
    if not visitor:
        import secrets
        visitor = secrets.token_hex(16)
        resp.set_cookie(VISITOR_COOKIE, visitor, max_age=VISITOR_MAX_AGE,
                        samesite="lax")
    session = request.cookies.get(SESSION_COOKIE)
    if not session:
        import secrets
        session = secrets.token_hex(16)
    resp.set_cookie(SESSION_COOKIE, session, max_age=SESSION_IDLE_SECONDS,
                    samesite="lax")
    resp.headers["Cache-Control"] = "no-store, max-age=0"

    referrer = (r or request.headers.get("referer") or "")[:1024]
    try:
        duration_ms = int(d or 0)
    except ValueError:
        duration_ms = 0

    _insert_view(visitor=visitor, session=session, path=path, host="site",
                 referrer=referrer, utm_source=utm_source[:128],
                 utm_medium=utm_medium[:128], utm_campaign=utm_campaign[:128],
                 ua=_ua(request), ip=_ip(request),
                 event=("leave" if ev == "leave" else "view"),
                 duration_ms=duration_ms, dedupe=(ev != "leave"))
    return resp


@router.get("/t.js")
def tracking_script():
    return Response(content=_TJS, media_type="application/javascript",
                    headers={"Cache-Control": "public, max-age=3600"})


# ------------------------------------------------------------------ admin report
def _fmt_secs(ms: int) -> str:
    if not ms:
        return "&ndash;"
    s = round(ms / 1000)
    if s < 60:
        return f"{s}s"
    m, s = divmod(s, 60)
    return f"{m}m {s}s"


@router.get("/admin/metrics", response_class=Response)
def admin_metrics(token: str = "", days: int = 7):
    """Simple per-session journey report. Auth: ADMIN_TOKEN env."""
    import html as _h
    import datetime as _dt
    if not settings.admin_token or token != settings.admin_token:
        return Response("Not found", status_code=404)
    from app.models import AuditRequest, FinalCard, FunnelEvent

    db = SessionLocal()
    try:
        since = utcnow() - _dt.timedelta(days=max(1, min(days, 90)))
        views = db.scalars(select(PageView).where(
            PageView.created_at >= since).order_by(PageView.created_at)).all()
        # group by session
        sessions = {}
        for v in views:
            sessions.setdefault(v.session_id, []).append(v)

        rows = []
        for sid, evs in sessions.items():
            views_only = [e for e in evs if e.event == "view"]
            leaves = {e.path: e.duration_ms for e in evs if e.event == "leave"}
            if not views_only:
                continue
            first = views_only[0]
            visitor = first.visitor_id
            # landing source: external referrer or utm or direct
            src = ""
            if first.utm_source:
                src = f"utm: {first.utm_source} / {first.utm_medium or '-'}"
            elif first.referrer:
                host = urlsplit(first.referrer).netloc
                if host and "aisharc.com" not in host:
                    src = host
                else:
                    src = "(internal)"
            else:
                src = "(direct)"

            # pages with time on page (next view - this view, or leave ping)
            pages = []
            for i, e in enumerate(views_only):
                if leaves.get(e.path):
                    secs = leaves[e.path]
                elif i + 1 < len(views_only):
                    nxt = views_only[i + 1].created_at
                    cur = e.created_at
                    if cur.tzinfo is None:
                        cur = cur.replace(tzinfo=_dt.timezone.utc)
                    if nxt.tzinfo is None:
                        nxt = nxt.replace(tzinfo=_dt.timezone.utc)
                    secs = int((nxt - cur).total_seconds() * 1000)
                else:
                    secs = 0
                pages.append((e.path, secs))

            # link to business outcomes
            req = None
            if visitor:
                req = db.scalars(select(AuditRequest).where(
                    AuditRequest.visitor_id == visitor).order_by(
                    AuditRequest.id.desc())).first()
            finals = []
            if req:
                finals = db.scalars(select(FinalCard).where(
                    FinalCard.request_id == req.id)).all()
            rows.append(dict(sid=sid, visitor=visitor, src=src, pages=pages,
                             req=req, finals=finals, first=first))

        # render
        out = ['<!doctype html><html><head><meta charset="utf-8">'
               '<title>AI Sharc — visitor journeys</title>'
               '<style>body{font:14px/1.5 system-ui,sans-serif;margin:24px;color:#17212b}'
               'table{border-collapse:collapse;width:100%}td,th{border:1px solid #d5dde5;'
               'padding:6px 8px;vertical-align:top;text-align:left}th{background:#f2f6f9}'
               '.muted{color:#667}.pill{display:inline-block;padding:1px 8px;border-radius:9px;'
               'background:#e8f6f5;margin:2px 0}</style></head><body>']
        out.append(f"<h1>AI Sharc — visitor journeys (last {days} days)</h1>")
        out.append(f"<p class=muted>sessions: {len(rows)}</p>")
        out.append("<table><tr><th>when</th><th>source</th><th>pages &amp; time</th>"
                   "<th>submitted?</th><th>preliminary</th><th>final order</th></tr>")
        for r in sorted(rows, key=lambda x: x['first'].created_at, reverse=True)[:500]:
            first = r['first']
            when = first.created_at.strftime('%Y-%m-%d %H:%M UTC')
            pages_html = "<br>".join(
                f"{_h.escape(p)} <span class='muted'>({_fmt_secs(ms)})</span>"
                for p, ms in r['pages'])
            req = r['req']
            sub = f"{_h.escape(req.email)}<br><span class='muted'>{_h.escape(req.normalized_domain)}</span>" if req else "—"
            prelim = "viewed" if (req and req.card_id) else "—"
            final_html = "—"
            if r['finals']:
                f0 = r['finals'][0]
                final_html = (f"<span class=pill>grade {_h.escape(f0.grade)}</span> "
                              f"paid ${f0.price_paid_cents/100:.0f}<br>"
                              f"<span class='muted'>{f0.created_at.strftime('%Y-%m-%d')}</span>")
            out.append("<tr>"
                       f"<td>{when}</td><td>{_h.escape(r['src'])}</td><td>{pages_html}</td>"
                       f"<td>{sub}</td><td>{prelim}</td><td>{final_html}</td></tr>")
        out.append("</table></body></html>")
        return Response("".join(out), media_type="text/html; charset=utf-8")
    finally:
        db.close()
