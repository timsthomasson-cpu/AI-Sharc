"""Spec v2.36 s.13: RUN_SCOPE=monthly picks tonight's thirtieth of the firms plus firms overdue (>35 days)."""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import firm_registry as fr  # noqa: E402

UTC = datetime.timezone.utc


class TestMonthly(unittest.TestCase):
    def setUp(self):
        self.ids = ["firm-%03d" % i for i in range(300)]
        self.day = datetime.date(2026, 12, 23)
        self.fresh = {f: datetime.datetime(2026, 12, 20, tzinfo=UTC) for f in self.ids}

    def test_every_firm_once_in_30_days(self):
        seen = {}
        for k in range(30):
            d = self.day + datetime.timedelta(days=k)
            for f in fr.monthly_selection(self.ids, self.fresh, d):
                seen[f] = seen.get(f, 0) + 1
        self.assertEqual(set(seen), set(self.ids))
        self.assertTrue(all(v == 1 for v in seen.values()))

    def test_about_a_thirtieth(self):
        n = len(fr.monthly_selection(self.ids, self.fresh, self.day))
        self.assertTrue(2 <= n <= 25, n)

    def test_overdue_and_never_audited(self):
        latest = dict(self.fresh)
        latest["firm-001"] = datetime.datetime(2026, 11, 1, tzinfo=UTC)   # 52 days
        del latest["firm-002"]
        latest["firm-003"] = datetime.datetime(2026, 11, 20, tzinfo=UTC)  # 33 days: not overdue
        picked = fr.monthly_selection(self.ids, latest, self.day)
        self.assertIn("firm-001", picked)
        self.assertIn("firm-002", picked)
        if fr.firm_slot("firm-003") != fr.monthly_slot(self.day):
            self.assertNotIn("firm-003", picked)


if __name__ == "__main__":
    unittest.main()
