"""The Meta access check records address, country and model list, and never stops a run."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import meta_access as M  # noqa: E402

CFG = {"api": "https://api.meta.ai/v1", "key": "META_MODEL_API_KEY"}


def pages(url):
    return {M.IPINFO: '{"ip":"203.0.113.9","country":"US","region":"Virginia","city":"Ashburn","org":"AS1 Host"}',
            M.TRACE: "fl=1\nip=2001:db8::1\nloc=SG\n"}[url]


class Con:
    def __init__(self, broken=False):
        self.broken, self.sql, self.values, self.commits, self.rollbacks = broken, None, None, 0, 0

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, values):
        if self.broken:
            raise RuntimeError("no such table")
        self.sql, self.values = sql, values

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def patched(monkeypatch):
    monkeypatch.setattr(M, "outbound", lambda get=pages, real=M.outbound: real(get))
    monkeypatch.setattr(M, "api_address", lambda api: "198.51.100.7")


def test_both_lookups_are_kept_so_a_disagreement_shows():
    out = M.outbound(pages)
    assert (out["ip"], out["country"], out["ip_2"], out["country_2"]) == ("203.0.113.9", "US", "2001:db8::1", "SG")


def test_failed_or_odd_lookups_leave_blanks():
    def down(url):
        raise OSError("no network")
    assert set(M.outbound(down).values()) == {None}
    assert M.outbound(lambda url: '{"ip":"<html>"}' if url == M.IPINFO else "busy")["ip"] is None


def test_row_is_stored_with_an_empty_list(monkeypatch):
    patched(monkeypatch)
    con = Con()
    row = M.record(CFG, lambda *a: {"data": []}, con, "check only")
    assert row["models"] == [] and row["error"] is None and con.commits == 1
    assert con.sql.count("%s") == len(con.values)


def test_api_error_is_recorded_and_not_raised(monkeypatch):
    patched(monkeypatch)

    def refuse(*a):
        raise RuntimeError("HTTP 401: no")
    row = M.record(CFG, refuse, Con(), "check only")
    assert row["models"] is None and row["error"] == "HTTP 401: no"


def test_a_missing_table_does_not_stop_the_run(monkeypatch):
    patched(monkeypatch)
    con = Con(broken=True)
    assert M.record(CFG, lambda *a: {"data": [{"id": "muse-spark-1.3"}]}, con, "x")["models"] == ["muse-spark-1.3"]
    assert con.rollbacks == 1


def test_key_never_reaches_the_row_or_the_log(monkeypatch, capsys):
    patched(monkeypatch)
    monkeypatch.setenv("META_MODEL_API_KEY", "secret-key")
    row = M.record(CFG, lambda *a: {"data": []}, Con(), "check only")
    assert "secret-key" not in str(row) + capsys.readouterr().out
