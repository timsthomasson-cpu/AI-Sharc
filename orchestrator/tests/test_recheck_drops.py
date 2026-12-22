import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import recheck_drops as R  # noqa: E402


def test_sharp_drops_only_readable_and_20_points():
    new = {"a": {"grade": "D", "total_points": 4},          # 53 -> 4: drop
           "b": {"grade": "C", "total_points": 35},         # 50 -> 35: 15, not sharp
           "c": {"grade": "D", "total_points": 3, "no_readable_website": True},   # unreadable now: not re-read
           "d": {"grade": "", "total_points": 9, "unverified": True},
           "e": {"grade": "B", "total_points": 50}}         # no previous audit
    prev = {"a": 53, "b": 50, "c": 40, "d": 47}
    assert R.sharp_drops(new, prev) == [("a", 53, 4)]
