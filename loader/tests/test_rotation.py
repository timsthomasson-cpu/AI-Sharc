"""The five-ZIP rotation (Spec v2.36 s.3)."""
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import build_return_bundle as b  # noqa: E402
import rotation as r  # noqa: E402


class TestRotation(unittest.TestCase):
    def test_every_zip_every_five_nights_and_each_weekday_in_35(self):
        nights = [r.START + timedelta(d) for d in range(35)]
        self.assertEqual([r.zip_for(n) for n in nights[:6]], r.ORDER + r.ORDER[:1])
        for z in r.ORDER:
            self.assertEqual(sorted(n.weekday() for n in nights if r.zip_for(n) == z), list(range(7)))

    def test_houston_before_the_start(self):
        self.assertEqual(r.zip_for(r.START - timedelta(1)), "77002")

    def test_prompt_table_agrees_with_zip_for(self):
        lines = [x for x in r.prompt_block().splitlines() if "(file code " in x]
        self.assertEqual(len(lines), 5)
        seen = {}
        for line in lines:
            z = line.split("(file code ")[1].split(")")[0].split("-")[1]
            for d in line.split("): ")[1].split(", "):
                self.assertNotIn(d, seen)
                seen[d] = z
        self.assertEqual(len(seen), r.TABLE_DAYS)
        for i in range(r.TABLE_DAYS):
            n = r.START + timedelta(i)
            self.assertEqual(seen["%s %d" % (n.strftime("%b"), n.day)], r.zip_for(n))

    def test_san_antonio(self):
        self.assertEqual(b.town_zip("hvac-sanantonio-78230-t2"), ("San Antonio", "78230"))
        self.assertIn("includes San Antonio, TX 78230 for AC repair",
                      b.expected_task("meta-muse", "hvac-sanantonio-78230-t2")[0])

    def test_task_5_only_with_an_area_name(self):
        self.assertEqual(len(r.query_ids(date(2026, 12, 29))), 6)
        self.assertEqual([q[-2:] for q in r.query_ids(date(2026, 12, 30))], ["t1", "t2", "t3", "t4", "t6"])

    def test_off_rotation_is_a_warning(self):
        def m(agent, qid, ts):
            return b.NAME_RE.match("%s__%s__r1__%s__observation.md" % (agent, qid, ts))
        self.assertIsNone(b.off_rotation(m("meta-muse", "hvac-plano-75024-t1", "20261230T195500-0600")))
        self.assertIn("75024", b.off_rotation(m("meta-muse", "hvac-houston-77002-t1", "20261230T195500-0600")))
        self.assertIsNone(b.off_rotation(m("openai-api", "hvac-houston-77002-t1", "20261230T195500-0600")))
        self.assertIsNone(b.off_rotation(m("meta-muse", "hvac-houston-77002-t1", "20261223T195500-0600")))
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "meta-muse__hvac-houston-77002-t1__r1__20261230T195500-0600__observation.md"), "w").close()
            out = b.main(d, os.path.join(d, "o.json"))
            self.assertEqual((len(out["warnings"]), out["problems"]), (1, []))


if __name__ == "__main__":
    unittest.main()
