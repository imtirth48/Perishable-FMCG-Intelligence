"""Tests for the FreshPulse CSV extraction stage."""

import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.database import TABLE_COLUMNS
from pipelines.extract import extract_csv, extract_available


class ExtractionTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.source_dir = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_csv(self, dataset_name, columns=None):
        columns = columns or TABLE_COLUMNS[dataset_name]

        sample_row = {
            column: f"sample_{column}"
            for column in columns
        }

        frame = pd.DataFrame([sample_row])
        frame.to_csv(
            self.source_dir / f"{dataset_name}.csv",
            index=False
        )

    def test_extract_valid_csv(self):
        self.create_csv("sales")

        result = extract_csv("sales", self.source_dir)

        self.assertEqual(len(result), 1)
        self.assertEqual(
            list(result.columns),
            TABLE_COLUMNS["sales"]
        )

    def test_extract_rejects_missing_columns(self):
        self.create_csv(
            "sales",
            columns=["sale_id", "sale_date", "store_id"]
        )

        with self.assertRaises(ValueError):
            extract_csv("sales", self.source_dir)

    def test_extract_rejects_unknown_dataset(self):
        with self.assertRaises(ValueError):
            extract_csv("unknown_table", self.source_dir)

    def test_extract_available_reads_present_files(self):
        self.create_csv("sales")
        self.create_csv("products")

        result = extract_available(self.source_dir)

        self.assertIn("sales", result)
        self.assertIn("products", result)
        self.assertEqual(len(result), 2)


if __name__ == "__main__":
    unittest.main()