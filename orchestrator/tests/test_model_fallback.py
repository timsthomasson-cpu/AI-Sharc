"""22 Dec 2026: a listed model the API refuses as model_not_found gives way to the next in the list."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openai_shopping_query as q  # noqa: E402

NF = q.ApiError(404, '{"error":{"code":"model_not_found"}}')


class TestFallback(unittest.TestCase):
    def test_next(self):
        cfg = q.PROVIDERS["meta"]
        self.assertEqual(q.next_model(cfg, "muse-spark-1.3", NF), "muse-spark-1.2")
        self.assertEqual(q.next_model(cfg, "muse-spark-1.2", NF), "muse-spark-1.1")
        self.assertIsNone(q.next_model(cfg, "muse-spark-1.1", NF))

    def test_other_errors_not_retried(self):
        cfg = q.PROVIDERS["meta"]
        self.assertIsNone(q.next_model(cfg, "muse-spark-1.3", q.ApiError(429, "no credits")))
        self.assertIsNone(q.next_model(cfg, "muse-spark-1.3", RuntimeError("x")))


if __name__ == "__main__":
    unittest.main()
