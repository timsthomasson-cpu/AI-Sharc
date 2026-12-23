"""The town of a ZIP with no shopping run yet comes from tx_zips (hvac-sanantonio-78230 -> San Antonio)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import firm_registry as FR  # noqa: E402


class Cur:
    def __init__(self, cities, run=None):
        self.cities, self.run, self.row = cities, run, None

    def execute(self, sql, params):
        if "from agent_runs" in sql:
            self.row = self.run
        else:
            city = self.cities.get(params[0])
            self.row = (city,) if city else None

    def fetchone(self):
        return self.row


def test_two_word_town():
    ctx = FR.query_context(Cur({"78230": "San Antonio"}), "hvac-sanantonio-78230-t2")
    assert ctx["town"] == "San Antonio"
    assert "San Antonio, TX 78230" in ctx["task_text"]


def test_one_word_town_unchanged():
    assert FR.query_context(Cur({"75024": "Plano"}), "hvac-plano-75024-t2")["town"] == "Plano"


def test_unknown_or_different_zip_falls_back():
    assert FR.query_context(Cur({}), "hvac-plano-75024-t2")["town"] == "Plano"
    assert FR.query_context(Cur({"75024": "Frisco"}), "hvac-plano-75024-t2")["town"] == "Plano"


def test_shopping_run_still_wins():
    cur = Cur({"77002": "Houston"}, run=("Find all ...", "Houston, TX 77002"))
    ctx = FR.query_context(cur, "hvac-houston-77002-t2")
    assert (ctx["town"], ctx["task_text"]) == ("Houston", "Find all ...")
