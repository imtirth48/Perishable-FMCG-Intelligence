
"""Tests for FreshPulse ETL audit logging."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from pipelines.audit import start_run, finish_run


class AuditLoggingTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "warehouse.db"

    def tearDown(self):
        self.temp_dir.cleanup()

    def read_run(self, run_id):
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row

        try:
            row = connection.execute(
                "SELECT * FROM etl_audit WHERE run_id = ?",
                (run_id,),
            ).fetchone()

            return dict(row)

        finally:
            connection.close()

    def test_start_run_creates_running_record(self):
        run_id = start_run(
            self.db_path,
            source_path="data/raw",
            output_path="data/processed",
        )

        record = self.read_run(run_id)

        self.assertEqual(record["status"], "RUNNING")
        self.assertIsNotNone(record["started_at"])
        self.assertIsNone(record["finished_at"])
        self.assertEqual(record["source_path"], "data/raw")

    def test_finish_success_records_metrics(self):
        run_id = start_run(self.db_path)

        finish_run(
            self.db_path,
            run_id,
            "SUCCESS",
            datasets_processed=2,
            rows_extracted=1020,
            rows_accepted=1000,
            rows_rejected=20,
            rows_loaded=1000,
            duration_seconds=2.45,
        )

        record = self.read_run(run_id)

        self.assertEqual(record["status"], "SUCCESS")
        self.assertEqual(record["datasets_processed"], 2)
        self.assertEqual(record["rows_extracted"], 1020)
        self.assertEqual(record["rows_accepted"], 1000)
        self.assertEqual(record["rows_rejected"], 20)
        self.assertEqual(record["rows_loaded"], 1000)
        self.assertEqual(record["duration_seconds"], 2.45)
        self.assertIsNotNone(record["finished_at"])

    def test_finish_failure_records_error(self):
        run_id = start_run(self.db_path)

        finish_run(
            self.db_path,
            run_id,
            "FAILED",
            error_type="FileNotFoundError",
            error_message="Source CSV not found.",
        )

        record = self.read_run(run_id)

        self.assertEqual(record["status"], "FAILED")
        self.assertEqual(
            record["error_type"],
            "FileNotFoundError",
        )
        self.assertEqual(
            record["error_message"],
            "Source CSV not found.",
        )

    def test_invalid_status_is_rejected(self):
        run_id = start_run(self.db_path)

        with self.assertRaises(ValueError):
            finish_run(
                self.db_path,
                run_id,
                "RUNNING",
            )

    def test_unknown_run_id_is_rejected(self):
        with self.assertRaises(LookupError):
            finish_run(
                self.db_path,
                999,
                "SUCCESS",
            )


if __name__ == "__main__":
    unittest.main()
