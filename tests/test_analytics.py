"""Run with: python -m unittest discover -s tests"""
import sys
from pathlib import Path
import unittest
from io import BytesIO
import pandas as pd
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.demo_data import build_demo_frames
from src.analytics import inventory_enriched, category_metrics, product_health
from src.exports import dataframe_to_excel

class AnalyticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames = build_demo_frames()

    def test_demo_frame_sizes(self):
        self.assertEqual(len(self.frames["products"]), 12)
        self.assertEqual(len(self.frames["sales"]), 1080)
        self.assertEqual(len(self.frames["purchase_journey"]), 520)
        self.assertEqual(len(self.frames["consumer_feedback"]), 360)

    def test_inventory_enrichment_is_safe_twice(self):
        products = self.frames["products"]
        inventory = self.frames["inventory"].copy()
        inventory["received_date"] = pd.to_datetime(inventory["received_date"])
        inventory["expiry_date"] = pd.to_datetime(inventory["expiry_date"])
        once = inventory_enriched(inventory, products)
        twice = inventory_enriched(once, products)
        self.assertIn("shelf_life_days", twice.columns)
        self.assertNotIn("shelf_life_days_x", twice.columns)
        self.assertNotIn("shelf_life_days_y", twice.columns)
        self.assertIn("days_remaining", twice.columns)

    def test_product_health_in_raw_and_enriched_inventory(self):
        f = self.frames
        inv = f["inventory"].copy()
        inv["received_date"] = pd.to_datetime(inv["received_date"])
        inv["expiry_date"] = pd.to_datetime(inv["expiry_date"])
        raw_result = product_health(f["products"], f["sales"], inv, f["consumer_feedback"])
        enriched = inventory_enriched(inv, f["products"])
        enriched_result = product_health(f["products"], f["sales"], enriched, f["consumer_feedback"])
        self.assertEqual(len(raw_result), 12)
        self.assertEqual(len(enriched_result), 12)
        self.assertTrue(raw_result["health_score"].between(0,100).all())

    def test_category_metrics(self):
        cat = category_metrics(self.frames["products"], self.frames["sales"], self.frames["inventory"])
        self.assertEqual(len(cat), 5)
        self.assertTrue((cat["units_sold"] >= 0).all())

    def test_excel_export_contains_chart_data(self):
        sample = pd.DataFrame({"category":["Dairy","Bakery"],"sales_value":[1234,567]})
        workbook_bytes = dataframe_to_excel(sample, "Category performance")
        workbook = load_workbook(BytesIO(workbook_bytes), data_only=True)
        sheet = workbook["Category performance"]
        self.assertEqual(sheet["A1"].value, "category")
        self.assertEqual(sheet["B2"].value, 1234)
        self.assertEqual(sheet.freeze_panes, "A2")

if __name__ == "__main__":
    unittest.main()
