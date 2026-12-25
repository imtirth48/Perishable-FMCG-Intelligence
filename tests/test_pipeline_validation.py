"""Tests for FreshPulse data-quality validation."""

import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipelines.validate import validate_dataset, validate_datasets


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


def sales_row(**overrides):
    row = {
        "sale_id": 1001,
        "sale_date": "2026-12-23",
        "store_id": "Vadodara Central",
        "product_id": "P001",
        "quantity": 10,
        "unit_price": 64,
        "promotion_flag": 0,
    }
    row.update(overrides)
    return row


class ValidationTests(unittest.TestCase):

    def test_valid_product_is_accepted(self):
        result = validate_dataset(
            "products",
            pd.DataFrame([product_row()])
        )

        self.assertEqual(result["accepted_rows"], 1)
        self.assertEqual(result["rejected_rows"], 0)

    def test_invalid_shelf_life_is_rejected(self):
        result = validate_dataset(
            "products",
            pd.DataFrame([
                product_row(shelf_life_days=0)
            ])
        )

        self.assertEqual(result["accepted_rows"], 0)
        self.assertEqual(result["rejected_rows"], 1)
        self.assertIn(
            "shelf_life_days must be at least 1",
            result["rejected"].iloc[0]["_rejection_reason"]
        )

    def test_duplicate_product_ids_are_rejected(self):
        result = validate_dataset(
            "products",
            pd.DataFrame([
                product_row(),
                product_row(product_name="Another Milk"),
            ])
        )

        self.assertEqual(result["rejected_rows"], 2)
        self.assertEqual(result["accepted_rows"], 0)

    def test_negative_sales_quantity_is_rejected(self):
        result = validate_dataset(
            "sales",
            pd.DataFrame([
                sales_row(quantity=-5)
            ]),
            reference_data={
                "products": pd.DataFrame([product_row()])
            }
        )

        self.assertEqual(result["rejected_rows"], 1)
        self.assertIn(
            "quantity must be at least 1",
            result["rejected"].iloc[0]["_rejection_reason"]
        )

    def test_unknown_product_reference_is_rejected(self):
        result = validate_dataset(
            "sales",
            pd.DataFrame([
                sales_row(product_id="P999")
            ]),
            reference_data={
                "products": pd.DataFrame([product_row()])
            }
        )

        self.assertEqual(result["rejected_rows"], 1)
        self.assertIn(
            "does not match a valid products record",
            result["rejected"].iloc[0]["_rejection_reason"]
        )

    def test_inventory_expiry_before_received_is_rejected(self):
        inventory = pd.DataFrame([{
            "batch_id": "B001",
            "product_id": "P001",
            "store_id": "Vadodara Central",
            "batch_qty": 10,
            "received_date": "2026-12-23",
            "expiry_date": "2026-12-20",
        }])

        result = validate_dataset(
            "inventory",
            inventory,
            reference_data={
                "products": pd.DataFrame([product_row()])
            }
        )

        self.assertEqual(result["rejected_rows"], 1)
        self.assertIn(
            "expiry_date cannot be before received_date",
            result["rejected"].iloc[0]["_rejection_reason"]
        )

    def test_bundle_checks_against_valid_parent_records(self):
        invalid_products = pd.DataFrame([
            product_row(shelf_life_days=0)
        ])

        sales = pd.DataFrame([sales_row()])

        results = validate_datasets({
            "products": invalid_products,
            "sales": sales,
        })

        self.assertEqual(
            results["products"]["accepted_rows"], 0
        )
        self.assertEqual(
            results["sales"]["rejected_rows"], 1
        )


if __name__ == "__main__":
    unittest.main()