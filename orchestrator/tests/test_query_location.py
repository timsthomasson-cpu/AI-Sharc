"""Each API query carries its own town as the shopper's location; QUERY_IDS=rotation runs tonight's ZIP."""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openai_shopping_query as q  # noqa: E402


def test_location_is_the_querys_town():
    assert q.location_for("hvac-sanantonio-78230-t4")["city"] == "San Antonio"
    assert q.location_for("hvac-houston-77002-t1") == {
        "type": "approximate", "country": "US", "region": "Texas", "city": "Houston"}


def test_location_is_sent_and_dropped_when_refused(monkeypatch):
    sent = []

    def call(cfg, method, path, body):
        sent.append(body["tools"][0].get("user_location"))
        if sent[-1]:
            raise q.ApiError(400, "user_location not supported")
        return {"id": "x"}
    monkeypatch.setattr(q, "call", call)
    _, used, _ = q.ask({}, "m", "hi", [], None, q.location_for("hvac-plano-75024-t1"))
    assert [s and s["city"] for s in sent] == ["Plano", None]
    assert used is None


def test_query_ids_setting():
    assert q.chosen_query_ids("", date(2026, 12, 30)) == ["hvac-houston-77002-t%d" % n for n in (1, 2, 3)]
    assert q.chosen_query_ids("a, b", date(2026, 12, 30)) == ["a", "b"]
    assert q.chosen_query_ids("rotation", date(2026, 12, 31))[0] == "hvac-sanantonio-78230-t1"
