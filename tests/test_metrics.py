"""Hand-checkable tests for the Appendix-C scoring helpers (stdlib unittest)."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ashare_pit.metrics import (  # noqa: E402
    bias_corrected, capped_error, cluster_bootstrap_p, hit, score_records, spearman, surprise_z,
)


class TestCappedError(unittest.TestCase):
    def test_basic(self):
        # |110 - 100| / (100 * 0.1) = 1.0
        self.assertAlmostEqual(capped_error(110, 100, 0.1, scale=100), 1.0)

    def test_cap_at_ten(self):
        self.assertEqual(capped_error(1000, 100, 0.01, scale=100), 10.0)

    def test_bad_sigma(self):
        with self.assertRaises(ValueError):
            capped_error(1, 1, 0)


class TestHit(unittest.TestCase):
    def test_hit_miss_tie(self):
        self.assertTrue(hit(1.10, 1.09, 1.04))
        self.assertFalse(hit(1.01, 1.09, 1.04))
        self.assertIsNone(hit(1.04, 1.09, 1.04))

    def test_miss_below(self):
        self.assertFalse(hit(1.10, 1.00, 1.04))  # predicted beat, actual miss


class TestBiasCorrected(unittest.TestCase):
    def test_only_positive_median(self):
        # median -0.02 -> no lift (never lowers)
        self.assertAlmostEqual(bias_corrected(100.0, [-0.05, -0.02, -0.01]), 100.0)

    def test_ratio_and_diff(self):
        past = [0.01, 0.03, 0.02]  # median 0.02
        self.assertAlmostEqual(bias_corrected(100.0, past, "ratio"), 102.0)
        self.assertAlmostEqual(bias_corrected(100.0, past, "diff"), 100.02)


class TestSpearman(unittest.TestCase):
    def test_perfect(self):
        self.assertAlmostEqual(spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)

    def test_inverse(self):
        self.assertAlmostEqual(spearman([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)

    def test_ties_use_average_ranks(self):
        # ranks x = [1, 2.5, 2.5, 4], ranks y = [1, 2, 3, 4]
        r = spearman([1, 2, 2, 3], [1, 2, 3, 4])
        self.assertAlmostEqual(r, 0.9486832980505138, places=6)


class TestSurpriseZ(unittest.TestCase):
    def test_ratio(self):
        zp, za = surprise_z(1.10, 1.09, 1.04, 0.05, "ratio")
        # k = |consensus| = 1.04 -> (1.10-1.04)/(1.04*0.05) = 1.1538
        self.assertAlmostEqual(zp, 1.1538461538461537, places=6)
        self.assertLess(za, zp)

    def test_clip(self):
        zp, za = surprise_z(2.0, 1.04, 1.04, 0.001, "ratio")
        self.assertEqual(zp, 10.0)
        self.assertEqual(za, 0.0)


class TestClusterBootstrap(unittest.TestCase):
    def test_all_positive_is_significant(self):
        res = cluster_bootstrap_p([0.2, 0.3, 0.1, 0.25, 0.15], n_boot=500, seed=1)
        self.assertLess(res["p_one_sided"], 0.05)

    def test_mixed_is_not(self):
        res = cluster_bootstrap_p([0.2, -0.3, 0.1, -0.25, 0.15], n_boot=500, seed=1)
        self.assertGreater(res["p_one_sided"], 0.2)


class TestScoreRecords(unittest.TestCase):
    def test_smoke(self):
        recs = [
            {"company": "A", "metric": "revenue", "pred": 110, "actual": 105, "consensus": 100,
             "sigma": 0.05, "kind": "ratio"},
            {"company": "A", "metric": "revenue", "pred": 98, "actual": 105, "consensus": 100,
             "sigma": 0.05, "kind": "ratio"},   # predicted miss, actual beat
            {"company": "B", "metric": "revenue", "pred": 100, "actual": 100, "consensus": 100,
             "sigma": 0.05, "kind": "ratio"},   # tie -> skipped in hit rate
        ]
        out = score_records(recs)
        self.assertEqual(out["n_records"], 3)
        self.assertIsNotNone(out["prediction_error"])
        self.assertIsNotNone(out["hit_rate"])
        self.assertIsNotNone(out["surprise_correlation"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
