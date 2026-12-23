"""The follow-up runner: keeps each run's own location, and can ask about named firms only (RUN_FIRM_IDS)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db  # noqa: E402
import outlier_followups as F  # noqa: E402

PLANO = {"type": "approximate", "country": "US", "region": "Texas", "city": "Plano"}


class Cur:
    """Answers the runner's queries: one unnamed firm, no earlier question, one stored turn."""
    def __init__(self, log, loc):
        self.log, self.loc, self.rows = log, loc, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.log.append((sql, params))
        if "firm_id = any" in sql or "with latest" in sql:
            self.rows = [("run1", "hvac-plano-75024-t2", "RMP Plumbing", None, None, "not named")]
        elif "select 1 from staging" in sql:
            self.rows = []
        elif "response->>'id'" in sql:
            self.rows = [(1, "gpt-x", "resp_1", self.loc)]
        else:
            self.rows = []

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


class Con:
    def __init__(self, log, loc):
        self.log, self.loc = log, loc

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return Cur(self.log, self.loc)

    def commit(self):
        pass


def run(monkeypatch, loc, ids="rmp-plumbing", dry=""):
    log, asked = [], []
    monkeypatch.setattr(db, "connect", lambda: Con(log, loc))
    monkeypatch.setenv("AGENTS", "openai-api")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setenv("RUN_FIRM_IDS", ids)
    monkeypatch.setenv("DRY_RUN", dry)

    def ask(cfg, model, text, history, prev, location):
        asked.append((text, prev, location))
        return {"id": "r2", "output_text": "because"}, location, True
    monkeypatch.setattr(F.Q, "ask", ask)
    assert F.main() == 0
    return log, asked


def test_asks_the_named_firm_with_the_runs_own_location(monkeypatch):
    log, asked = run(monkeypatch, PLANO)
    assert asked == [("What made RMP Plumbing not appear on your list?", "resp_1", PLANO)]
    assert log[0][1]["ids"] == ["rmp-plumbing"]
    assert any("insert into staging.api_returns" in sql and '"Plano"' in params[6] for sql, params in log if params)


def test_no_location_stays_none(monkeypatch):
    assert run(monkeypatch, {"type": "none", "note": "x"})[1][0][2] is None


def test_without_ids_the_outlier_rules_are_used(monkeypatch):
    assert "ids" not in run(monkeypatch, PLANO, ids="")[0][0][1]


def test_dry_run_lists_an_unranked_firm_and_asks_nothing(monkeypatch):
    assert run(monkeypatch, PLANO, dry="1")[1] == []
