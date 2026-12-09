"""Test-wide guards: no live Google Places or Playwright call from any test.

The Google Places key is removed from the environment, the per-process
Google read cache is cleared, and the network entry points of the Places
reader and the Yelp Playwright reader fail loudly unless a test replaces
them with a mock.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aisharc_harness.evidence import google_places as GP  # noqa: E402
from aisharc_harness.evidence import google_yelp as GY  # noqa: E402
from aisharc_harness.evidence import yelp_api as YA  # noqa: E402
from aisharc_harness.evidence import fetchers as FE  # noqa: E402
from aisharc_harness.evidence import second_network as SN  # noqa: E402


def _no_network(*_a, **_k):
    raise AssertionError("live network call attempted in a test")


@pytest.fixture(autouse=True)
def _no_live_google_or_playwright(monkeypatch):
    monkeypatch.delenv(GP.API_KEY_ENV, raising=False)
    monkeypatch.setattr(GP, "_request", _no_network)
    monkeypatch.setattr(GY, "_playwright_get", _no_network)
    monkeypatch.delenv(YA.API_KEY_ENV, raising=False)
    monkeypatch.setattr(YA, "_request", _no_network)
    # No real DNS lookups or database reads: a no-answer is DEAD (domain does
    # not resolve) unless a test says otherwise, and there are no PC reads.
    monkeypatch.setattr(FE, "_domain_resolves", lambda url: False)
    monkeypatch.setattr(SN, "_query", lambda host: [])
    SN.clear_cache()
    try:
        import run_audit
        run_audit._GOOGLE_READS.clear()
        run_audit._CLOSURE_REVIEW.clear()
    except ImportError:
        pass
    yield


@pytest.fixture(autouse=True)
def _logic_labels(monkeypatch, request):
    """The rule tests check the Item logic, which still decides 'Not accessible'. Spec v2.17 (Tim,
    2026-12-03) records such Items as Missing; that relabelling is switched off here and tested on its
    own in test_v217_missing.py."""
    if "v217" not in request.node.fspath.basename:
        monkeypatch.setenv("AISHARC_NOT_ACCESSIBLE_AS_MISSING", "0")
