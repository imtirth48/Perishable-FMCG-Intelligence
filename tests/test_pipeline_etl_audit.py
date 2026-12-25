
"""Integration tests for ETL execution audit logging."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from pipelines.load import run_etl


class ETLAuditIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.db_path = self.root / "warehouse.db"

        self.pipeline_result = {
            "validation": {
                "products": {
                    "total_rows": 10,
                    "accepted_rows": 8,
                    "rejected_rows": 2,
                }
            },
            "transformed": {
                "products": pd.DataFrame({
                    "product_id": ["P001"]
                })
            },
            "output_paths": {},
        }

    def tearDown(self):
        self.temp_dir.cleanup()

    def read_audit(self):
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row

        try:
            rows = connection.execute(
                "SELECT * FROM etl_audit ORDER BY run_id"
            ).fetchall()

            return [dict(row) for row in rows]

        finally:
            connection.close()

    @patch("pipelines.load.load_datasets")
    @patch("pipelines.load.run_pipeline")
    def test_successful_etl_creates_success_audit(
        self,
        mock_pipeline,
        mock_load,
    ):
        mock_pipeline.return_value = self.pipeline_result
        mock_load.return_value = {"products": 8}

        result = run_etl(
            source_dir=self.root / "raw",
            output_dir=self.root / "processed",
            db_path=self.db_path,
        )

        records = self.read_audit()
        audit = records[0]

        self.assertEqual(audit["status"], "SUCCESS")
        self.assertEqual(audit["rows_extracted"], 10)
        self.assertEqual(audit["rows_accepted"], 8)
        self.assertEqual(audit["rows_rejected"], 2)
        self.assertEqual(audit["rows_loaded"], 8)
        self.assertEqual(audit["datasets_processed"], 1)

        self.assertEqual(
            result["audit_run_id"],
            audit["run_id"],
        )

    @patch("pipelines.load.load_datasets")
    @patch("pipelines.load.run_pipeline")
    def test_failed_load_creates_failure_audit(
        self,
        mock_pipeline,
        mock_load,
    ):
        mock_pipeline.return_value = self.pipeline_result
        mock_load.side_effect = RuntimeError(
            "Warehouse unavailable"
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Warehouse unavailable",
        ):
            run_etl(
                source_dir=self.root / "raw",
                output_dir=self.root / "processed",
                db_path=self.db_path,
            )

        records = self.read_audit()
        audit = records[0]

        self.assertEqual(audit["status"], "FAILED")
        self.assertEqual(audit["rows_extracted"], 10)
        self.assertEqual(audit["rows_accepted"], 8)
        self.assertEqual(audit["rows_rejected"], 2)
        self.assertEqual(
            audit["error_type"],
            "RuntimeError",
        )
        self.assertEqual(
            audit["error_message"],
            "Warehouse unavailable",
        )


if __name__ == "__main__":
    unittest.main()
