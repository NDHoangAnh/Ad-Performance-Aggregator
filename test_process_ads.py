#!/usr/bin/env python3
"""
Tests for process_ads.py
Run: python test_process_ads.py
"""

import csv
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
from process_ads import (
    new_campaign,
    calculate_metrics,
    top_by_ctr,
    top_by_cpa,
    stream_aggregate,
    write_csv,
    CTR_FIELDNAMES,
)



def make_csv(rows: list[dict], tmp_dir: Path, filename="test.csv") -> Path:
    """Write a list-of-dicts to a temporary CSV and return its path."""
    path = tmp_dir / filename
    fieldnames = list(rows[0].keys())
    with open(path, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path



class TestNewCampaign(unittest.TestCase):
    def test_defaults(self):
        b = new_campaign()
        self.assertEqual(b["impressions"], 0)
        self.assertEqual(b["clicks"], 0)
        self.assertEqual(b["spend"], Decimal("0"))
        self.assertEqual(b["conversions"], 0)
        self.assertEqual(b["bad_rows"], 0)


class TestCalculateMetrics(unittest.TestCase):
    def _make_campaigns(self):
        from collections import defaultdict
        campaigns = defaultdict(new_campaign)

        # Campaign A: normal
        campaigns["A"]["impressions"] = 1000
        campaigns["A"]["clicks"] = 50
        campaigns["A"]["spend"] = Decimal("200.00")
        campaigns["A"]["conversions"] = 10

        # Campaign B: zero impressions → CTR = 0
        campaigns["B"]["impressions"] = 0
        campaigns["B"]["clicks"] = 0
        campaigns["B"]["spend"] = Decimal("0")
        campaigns["B"]["conversions"] = 0

        # Campaign C: zero conversions → CPA = None
        campaigns["C"]["impressions"] = 500
        campaigns["C"]["clicks"] = 25
        campaigns["C"]["spend"] = Decimal("100.00")
        campaigns["C"]["conversions"] = 0

        return campaigns

    def test_ctr_normal(self):
        metrics = calculate_metrics(self._make_campaigns())
        a = next(m for m in metrics if m["campaign_id"] == "A")
        self.assertAlmostEqual(a["ctr"], 0.05)

    def test_ctr_zero_impressions(self):
        metrics = calculate_metrics(self._make_campaigns())
        b = next(m for m in metrics if m["campaign_id"] == "B")
        self.assertEqual(b["ctr"], 0.0)

    def test_cpa_normal(self):
        metrics = calculate_metrics(self._make_campaigns())
        a = next(m for m in metrics if m["campaign_id"] == "A")
        self.assertAlmostEqual(a["cpa"], 20.0)

    def test_cpa_zero_conversions_is_none(self):
        metrics = calculate_metrics(self._make_campaigns())
        c = next(m for m in metrics if m["campaign_id"] == "C")
        self.assertIsNone(c["cpa"])


class TestTopByCtr(unittest.TestCase):
    def _make_metrics(self, n=15):
        return [
            {"campaign_id": str(i), "ctr": i * 0.01, "cpa": 10.0}
            for i in range(n)
        ]

    def test_returns_top_n(self):
        result = top_by_ctr(self._make_metrics(15), n=10)
        self.assertEqual(len(result), 10)

    def test_sorted_descending(self):
        result = top_by_ctr(self._make_metrics(15), n=10)
        ctrs = [r["ctr"] for r in result]
        self.assertEqual(ctrs, sorted(ctrs, reverse=True))

    def test_fewer_than_n_campaigns(self):
        result = top_by_ctr(self._make_metrics(5), n=10)
        self.assertEqual(len(result), 5)


class TestTopByCpa(unittest.TestCase):
    def _make_metrics(self):
        return [
            {"campaign_id": "high",  "ctr": 0.01, "cpa": 500.0},
            {"campaign_id": "low",   "ctr": 0.02, "cpa": 5.0},
            {"campaign_id": "none",  "ctr": 0.03, "cpa": None},   # excluded
            {"campaign_id": "mid",   "ctr": 0.04, "cpa": 50.0},
        ]

    def test_excludes_none_cpa(self):
        result = top_by_cpa(self._make_metrics(), n=10)
        ids = {r["campaign_id"] for r in result}
        self.assertNotIn("none", ids)

    def test_sorted_ascending(self):
        result = top_by_cpa(self._make_metrics(), n=10)
        cpas = [r["cpa"] for r in result]
        self.assertEqual(cpas, sorted(cpas))

    def test_first_is_lowest(self):
        result = top_by_cpa(self._make_metrics(), n=10)
        self.assertEqual(result[0]["campaign_id"], "low")


class TestStreamAggregate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_basic_aggregation(self):
        rows = [
            {"campaign_id": "X", "impressions": "1000", "clicks": "100", "spend": "50.00", "conversions": "5"},
            {"campaign_id": "X", "impressions": "500",  "clicks": "50",  "spend": "25.00", "conversions": "2"},
            {"campaign_id": "Y", "impressions": "200",  "clicks": "10",  "spend": "10.00", "conversions": "1"},
        ]
        path = make_csv(rows, self.tmp_dir)
        result = stream_aggregate(path)

        self.assertEqual(result["X"]["impressions"], 1500)
        self.assertEqual(result["X"]["clicks"], 150)
        self.assertAlmostEqual(float(result["X"]["spend"]), 75.0)
        self.assertEqual(result["X"]["conversions"], 7)

        self.assertEqual(result["Y"]["impressions"], 200)

    def test_skips_bad_rows(self):
        rows = [
            {"campaign_id": "A", "impressions": "100",    "clicks": "10", "spend": "5.00", "conversions": "1"},
            {"campaign_id": "A", "impressions": "BROKEN", "clicks": "10", "spend": "5.00", "conversions": "1"},
            {"campaign_id": "A", "impressions": "200",    "clicks": "20", "spend": "10.00","conversions": "2"},
        ]
        path = make_csv(rows, self.tmp_dir)
        result = stream_aggregate(path)
        # Only rows 0 and 2 should be counted
        self.assertEqual(result["A"]["impressions"], 300)
        self.assertEqual(result["A"]["bad_rows"], 1)

    def test_skips_empty_campaign_id(self):
        rows = [
            {"campaign_id": "",  "impressions": "100", "clicks": "10", "spend": "5.00", "conversions": "1"},
            {"campaign_id": "B", "impressions": "100", "clicks": "10", "spend": "5.00", "conversions": "1"},
        ]
        path = make_csv(rows, self.tmp_dir)
        result = stream_aggregate(path)
        self.assertNotIn("", result)
        self.assertIn("B", result)

    def test_negative_values_skipped(self):
        rows = [
            {"campaign_id": "C", "impressions": "-100", "clicks": "10", "spend": "5.00", "conversions": "1"},
            {"campaign_id": "C", "impressions": "100",  "clicks": "10", "spend": "5.00", "conversions": "1"},
        ]
        path = make_csv(rows, self.tmp_dir)
        result = stream_aggregate(path)
        self.assertEqual(result["C"]["impressions"], 100)

    def test_exits_on_missing_columns(self):
        rows = [{"campaign_id": "A", "clicks": "10"}]
        path = make_csv(rows, self.tmp_dir)
        with self.assertRaises(SystemExit):
            stream_aggregate(path)

    def test_case_insensitive_headers(self):
        # Write a CSV manually with uppercase headers
        path = self.tmp_dir / "upper.csv"
        with open(path, "w", newline="") as fh:
            fh.write("Campaign_ID,Impressions,Clicks,Spend,Conversions\n")
            fh.write("D,100,10,5.00,1\n")
        result = stream_aggregate(path)
        self.assertIn("D", result)


class TestWriteCsv(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_writes_correct_fields(self):
        rows = [
            {"campaign_id": "A", "impressions": 1000, "clicks": 50, "ctr": 0.05},
        ]
        path = self.tmp_dir / "out.csv"
        write_csv(rows, CTR_FIELDNAMES, path)

        with open(path) as fh:
            reader = csv.DictReader(fh)
            data = list(reader)

        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["campaign_id"], "A")
        self.assertIn("ctr", data[0])



class TestIntegration(unittest.TestCase):
    """End-to-end: generate synthetic data, run full pipeline, check outputs."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _build_input(self, n_campaigns=20, rows_per_campaign=5):
        import random
        random.seed(42)
        rows = []
        for cid in range(n_campaigns):
            for _ in range(rows_per_campaign):
                impressions = random.randint(100, 10_000)
                clicks = random.randint(0, impressions)
                spend = round(random.uniform(1, 500), 2)
                conversions = random.randint(0, clicks)
                rows.append({
                    "campaign_id": f"camp_{cid:03d}",
                    "impressions": impressions,
                    "clicks": clicks,
                    "spend": spend,
                    "conversions": conversions,
                })
        return make_csv(rows, self.tmp_dir, "synthetic.csv")

    def test_full_pipeline(self):
        input_path = self._build_input(20, 5)
        output_dir = self.tmp_dir / "out"

        # Simulate CLI call
        sys.argv = [
            "process_ads.py",
            "--input", str(input_path),
            "--output", str(output_dir),
        ]

        from process_ads import main
        main()

        ctr_path = output_dir / "top10_ctr.csv"
        cpa_path = output_dir / "top10_cpa.csv"

        self.assertTrue(ctr_path.exists(), "top10_ctr.csv not created")
        self.assertTrue(cpa_path.exists(), "top10_cpa.csv not created")

        with open(ctr_path) as fh:
            ctr_rows = list(csv.DictReader(fh))
        with open(cpa_path) as fh:
            cpa_rows = list(csv.DictReader(fh))

        # At most 10 rows each
        self.assertLessEqual(len(ctr_rows), 10)
        self.assertLessEqual(len(cpa_rows), 10)

        # CTR descending
        ctrs = [float(r["ctr"]) for r in ctr_rows]
        self.assertEqual(ctrs, sorted(ctrs, reverse=True))

        # CPA ascending
        cpas = [float(r["cpa"]) for r in cpa_rows]
        self.assertEqual(cpas, sorted(cpas))

        # No None CPA in cpa output
        for r in cpa_rows:
            self.assertNotEqual(r["cpa"], "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
