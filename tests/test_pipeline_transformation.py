
"""Tests for the FreshPulse transformation stage."""

import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipelines.transform import (
    transform_dataset,
    transform_datasets,
    write_processed_datasets,
)
from pipelines.validate import validate_datasets


def product_row(**overrides):
    row = {
        "product_id": "P001",
        "product_name": "Milk 1L",
        "category": "Dairy",
        "brand": "Demo",
        "shelf_life_days": 5,
        "selling_price": 64,
        "cost_price": 48,
        "pack_size": 12,
        "unit": "pack",
    }
    row.update(overrides)
    return row


class TransformationTests(unittest.TestCase):

    def test_text_is_trimmed_and_numeric_types_are_converted(self):
        source = pd.DataFrame([
            product_row(
                product_name="  Milk   1L  ",
                category=" Dairy ",
                shelf_life_days="5",
                selling_price="64.50",
                cost_price="48",
            )
        ])

        result = transform_dataset("products", source)

        self.assertEqual(result.iloc[0]["product_name"], "Milk 1L")
        self.assertEqual(result.iloc[0]["category"], "Dairy")
        self.assertEqual(int(result.iloc[0]["shelf_life_days"]), 5)
        self.assertEqual(float(result.iloc[0]["selling_price"]), 64.50)

    def test_empty_optional_numeric_values_remain_missing(self):
        source = pd.DataFrame([
            product_row(cost_price="", pack_size="")
        ])

        result = transform_dataset("products", source)

        self.assertTrue(pd.isna(result.iloc[0]["cost_price"]))
        self.assertTrue(pd.isna(result.iloc[0]["pack_size"]))

    def test_date_is_converted_to_datetime(self):
        source = pd.DataFrame([{
            "sale_id": 1001,
            "sale_date": "2026-12-23",
            "store_id": " Store A ",
            "product_id": "P001",
            "quantity": "10",
            "unit_price": "64.50",
            "promotion_flag": "0",
        }])

        result = transform_dataset("sales", source)

        self.assertTrue(
            pd.api.types.is_datetime64_any_dtype(result["sale_date"])
        )
        self.assertEqual(
            result.iloc[0]["sale_date"].strftime("%Y-%m-%d"),
            "2026-12-23",
        )

    def test_source_dataframe_is_not_modified(self):
        source = pd.DataFrame([
            product_row(product_name="  Milk 1L  ")
        ])
        original = source.copy(deep=True)

        transform_dataset("products", source)

        pd.testing.assert_frame_equal(source, original)

    def test_only_validated_records_are_transformed(self):
        source = pd.DataFrame([
            product_row(product_id="P001"),
            product_row(product_id="P002", shelf_life_days=0),
        ])

        validation = validate_datasets({"products": source})
        result = transform_datasets(validation)

        self.assertEqual(len(result["products"]), 1)
        self.assertEqual(
            result["products"].iloc[0]["product_id"],
            "P001",
        )

    def test_processed_csv_is_written(self):
        source = pd.DataFrame([product_row()])
        transformed = transform_dataset("products", source)

        with tempfile.TemporaryDirectory() as temp_dir:
            paths = write_processed_datasets(
                {"products": transformed},
                Path(temp_dir),
            )

            self.assertTrue(paths["products"].is_file())

            saved = pd.read_csv(paths["products"])
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved.iloc[0]["product_id"], "P001")


if __name__ == "__main__":
    unittest.main()
