"""Tests for FreshPulse warehouse loading."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from pipelines.load import load_datasets


def product_row(**overrides):
    row = {
        "product_id": "P001",
        "product_name": "Milk 1L",
        "category": "Dairy",
        "brand": "Demo",
        "shelf_life_days": 5,
        "selling_price": 64.0,
        "cost_price": 48.0,
        "pack_size": 12,
        "unit": "pack",
    }
    row.update(overrides)
    return row


class WarehouseLoadingTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "warehouse.db"

    def tearDown(self):
        self.temp_dir.cleanup()

    def read_products(self):
        connection = sqlite3.connect(self.db_path)

        try:
            return pd.read_sql_query(
                "SELECT * FROM products",
                connection,
            )
        finally:
            connection.close()

    def test_load_creates_table_and_inserts_records(self):
        products = pd.DataFrame([product_row()])

        result = load_datasets(
            {"products": products},
            self.db_path,
        )

        self.assertEqual(result["products"], 1)

        saved = self.read_products()

        self.assertEqual(len(saved), 1)
        self.assertEqual(saved.iloc[0]["product_id"], "P001")

    def test_second_load_replaces_previous_snapshot(self):
        first = pd.DataFrame([
            product_row(product_id="P001")
        ])
        second = pd.DataFrame([
            product_row(product_id="P002")
        ])

        load_datasets({"products": first}, self.db_path)
        load_datasets({"products": second}, self.db_path)

        saved = self.read_products()

        self.assertEqual(len(saved), 1)
        self.assertEqual(saved.iloc[0]["product_id"], "P002")

    def test_failed_load_rolls_back_previous_data(self):
        original = pd.DataFrame([
            product_row(product_id="P001")
        ])

        load_datasets({"products": original}, self.db_path)

        duplicates = pd.DataFrame([
            product_row(product_id="P002"),
            product_row(product_id="P002"),
        ])

        with self.assertRaises(sqlite3.IntegrityError):
            load_datasets({"products": duplicates}, self.db_path)

        saved = self.read_products()

        self.assertEqual(len(saved), 1)
        self.assertEqual(saved.iloc[0]["product_id"], "P001")

    def test_missing_columns_are_rejected(self):
        incomplete = pd.DataFrame([
            {
                "product_id": "P001",
                "product_name": "Milk",
            }
        ])

        with self.assertRaises(ValueError):
            load_datasets({"products": incomplete}, self.db_path)

    def test_empty_dataset_clears_its_snapshot(self):
        original = pd.DataFrame([product_row()])

        load_datasets({"products": original}, self.db_path)

        empty = pd.DataFrame(columns=[
            "product_id",
            "product_name",
            "category",
            "brand",
            "shelf_life_days",
            "selling_price",
            "cost_price",
            "pack_size",
            "unit",
        ])

        result = load_datasets(
            {"products": empty},
            self.db_path,
        )

        self.assertEqual(result["products"], 0)
        self.assertEqual(len(self.read_products()), 0)


if __name__ == "__main__":
    unittest.main()