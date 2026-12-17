"""Unit tests for PIT consensus construction (synthetic report_rc frames)."""
import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from ashare_pit.consensus import normalize_quarter, pit_consensus, quarter_from_period  # noqa: E402


def _rc(rows):
    df = pd.DataFrame(rows, columns=["ts_code", "report_date", "org_name", "quarter",
                                     "op_rt", "np", "eps"])
    return df


class TestQuarterLabels(unittest.TestCase):
    def test_quarter_from_period(self):
        self.assertEqual(quarter_from_period("20251231"), "2025Q4")
        self.assertEqual(quarter_from_period("20250630"), "2025Q2")

    def test_normalize(self):
        self.assertEqual(normalize_quarter("2025q4"), "2025Q4")
        self.assertEqual(normalize_quarter("FY2025"), "2025Q4")
        self.assertEqual(normalize_quarter("20251231"), "2025Q4")


class TestPitConsensus(unittest.TestCase):
    def test_asof_filter_latest_per_org_and_median(self):
        rc = _rc([
            ("T", "20260401", "甲", "2025Q4", 100.0, 10.0, 1.0),
            ("T", "20260405", "甲", "2025Q4", 110.0, 11.0, 1.1),   # 甲 latest before asof
            ("T", "20260406", "乙", "2025Q4", 130.0, 13.0, 1.3),
            ("T", "20260407", "丙", "2025Q4", 160.0, 16.0, 1.6),   # after asof -> invisible
            ("T", "20260406", "乙", "2026Q4", 999.0, 99.0, 9.9),   # other period
        ])
        out = pit_consensus(rc, "2026-04-06", "2025Q4")
        self.assertEqual(out["n_orgs"], 2)
        self.assertEqual(out["median"]["op_rt"], 120.0)   # median(110, 130)
        self.assertEqual(out["median"]["np"], 12.0)
        # linear-interpolated quartiles for (110, 130): 115 / 125 -> IQR 10
        self.assertAlmostEqual(out["iqr"]["op_rt"], 10.0)

    def test_empty(self):
        rc = _rc([("T", "20260406", "乙", "2025Q4", 130.0, 13.0, 1.3)])
        out = pit_consensus(rc, "2026-04-01", "2025Q4")
        self.assertEqual(out["n_orgs"], 0)
        self.assertIsNone(out["median"]["op_rt"])

    def test_org_without_values_is_not_counted(self):
        # report_rc keeps stale reports whose rows for a later quarter are all NaN
        rc = _rc([
            ("T", "20220804", "老机构", "2025Q4", None, None, None),
            ("T", "20260406", "乙", "2025Q4", 130.0, 13.0, 1.3),
        ])
        out = pit_consensus(rc, "2026-04-06", "2025Q4")
        self.assertEqual(out["n_orgs"], 1)
        self.assertEqual(out["median"]["op_rt"], 130.0)

    def test_max_age_days_drops_stale(self):
        rc = _rc([
            ("T", "20230101", "老机构", "2025Q4", 1.0, 1.0, 1.0),
            ("T", "20260406", "乙", "2025Q4", 130.0, 13.0, 1.3),
        ])
        out = pit_consensus(rc, "2026-04-06", "2025Q4", max_age_days=365)
        self.assertEqual(out["n_orgs"], 1)
        self.assertEqual(out["median"]["op_rt"], 130.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
