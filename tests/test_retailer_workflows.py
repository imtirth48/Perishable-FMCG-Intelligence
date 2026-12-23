"""Run with: python -m unittest discover -s tests -v"""
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import date, timedelta
import unittest
import pandas as pd

import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from src import database
from src.operations import build_surplus_opportunities, build_impact_summary

class RetailerWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.old_db=database.DB_PATH
        self.old_dir=database.DATA_DIR
        database.DATA_DIR=Path(self.tmp.name)
        database.DB_PATH=Path(self.tmp.name)/"test.db"
        database.initialize_database()

    def tearDown(self):
        database.DB_PATH= self.old_db
        database.DATA_DIR= self.old_dir
        self.tmp.cleanup()

    def test_schema_and_demo_seed(self):
        expected={"products":12,"inventory":72,"sales":1080,"purchase_journey":520,
                  "consumer_feedback":360,"redistribution_partners":3}
        for table,count in expected.items():
            self.assertEqual(len(database.load_table(table)),count,table)
        self.assertGreater(len(database.load_table("waste_events")),0)
        self.assertGreater(len(database.load_table("surplus_actions")),0)

    def test_waste_event_reduces_batch_stock(self):
        inv=database.load_table("inventory")
        batch=inv.iloc[0]
        before=int(batch["batch_qty"])
        database.add_waste_event(batch["batch_id"],2,"Expired",notes="unit test")
        after=database.load_table("inventory")
        new_qty=int(after.loc[after["batch_id"]==batch["batch_id"],"batch_qty"].iloc[0])
        self.assertEqual(new_qty,before-2)
        event=database.load_table("waste_events").iloc[-1]
        self.assertEqual(int(event["quantity"]),2)

    def test_completed_markdown_reduces_batch_stock(self):
        inv=database.load_table("inventory")
        batch=inv.iloc[1]
        before=int(batch["batch_qty"])
        action_id=database.create_surplus_action(batch["batch_id"],2,"Markdown",discount_pct=20)
        database.update_surplus_action(action_id,"Completed")
        after=database.load_table("inventory")
        new_qty=int(after.loc[after["batch_id"]==batch["batch_id"],"batch_qty"].iloc[0])
        self.assertEqual(new_qty,before-2)

    def test_completed_transfer_moves_stock_to_destination(self):
        inv=database.load_table("inventory")
        batch=inv.iloc[2]
        before=int(batch["batch_qty"])
        action_id=database.create_surplus_action(batch["batch_id"],2,"Transfer",target_store="Test Destination")
        database.update_surplus_action(action_id,"Completed")
        after=database.load_table("inventory")
        source_qty=int(after.loc[after["batch_id"]==batch["batch_id"],"batch_qty"].iloc[0])
        destination=after[after["batch_id"]==f"TR{action_id:06d}"]
        self.assertEqual(source_qty,before-2)
        self.assertEqual(len(destination),1)
        self.assertEqual(destination.iloc[0]["store_id"],"Test Destination")
        self.assertEqual(int(destination.iloc[0]["batch_qty"]),2)

    def test_donation_deducts_only_when_delivered(self):
        partner=database.add_partner("Test Food Bank","Vadodara",accepted_categories="Dairy",capacity_units=20)
        inv=database.load_table("inventory")
        batch=inv.iloc[3]
        before=int(batch["batch_qty"])
        action_id=database.create_surplus_action(batch["batch_id"],2,"Donation",partner_id=partner)
        tx=database.load_table("redistribution_transactions")
        tx_row=tx[tx["action_id"]==action_id].iloc[0]
        database.update_redistribution(int(tx_row["transaction_id"]),"Scheduled",date.today()+timedelta(days=1))
        mid=database.load_table("inventory")
        self.assertEqual(int(mid.loc[mid["batch_id"]==batch["batch_id"],"batch_qty"].iloc[0]),before)
        database.update_redistribution(int(tx_row["transaction_id"]),"Delivered")
        end=database.load_table("inventory")
        self.assertEqual(int(end.loc[end["batch_id"]==batch["batch_id"],"batch_qty"].iloc[0]),before-2)
        completed=database.load_table("surplus_actions")
        self.assertEqual(completed.loc[completed["action_id"]==action_id,"status"].iloc[0],"Completed")

    def test_donation_rejects_partner_with_wrong_category(self):
        partner=database.add_partner("Bakery Partner","Vadodara",accepted_categories="Bakery",capacity_units=20)
        inv=database.load_table("inventory")
        today=pd.Timestamp.today().date()
        eligible=inv[(inv["product_id"]=="P001") & (pd.to_datetime(inv["expiry_date"]).dt.date>=today)]
        batch=eligible.iloc[0]
        with self.assertRaisesRegex(ValueError,"does not list Dairy"):
            database.create_surplus_action(batch["batch_id"],1,"Donation",partner_id=partner)

    def test_donation_respects_partner_capacity(self):
        partner=database.add_partner("Small Dairy Partner","Vadodara",accepted_categories="Dairy",capacity_units=1)
        inv=database.load_table("inventory")
        today=pd.Timestamp.today().date()
        eligible=inv[(inv["product_id"]=="P001") & (pd.to_datetime(inv["expiry_date"]).dt.date>=today) & (inv["batch_qty"]>=2)]
        batch=eligible.iloc[0]
        with self.assertRaisesRegex(ValueError,"capacity"):
            database.create_surplus_action(batch["batch_id"],2,"Donation",partner_id=partner)

    def test_surplus_opportunities_are_nonnegative(self):
        p=database.load_table("products")
        i=database.load_table("inventory")
        s=database.load_table("sales")
        result=build_surplus_opportunities(p,i,s)
        self.assertTrue((result["estimated_surplus_units"]>=0).all())
        self.assertTrue((result["estimated_surplus_units"]<=result["batch_qty"]).all())

    def test_impact_summary_separates_actual_outcomes(self):
        summary=build_impact_summary(
            database.load_table("waste_events"),
            database.load_table("surplus_actions"),
            database.load_table("redistribution_transactions")
        )
        self.assertGreaterEqual(summary["waste_units"],0)
        self.assertGreaterEqual(summary["donated_units"],0)

if __name__=="__main__":
    unittest.main()
