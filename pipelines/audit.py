"""Execution audit logging for the FreshPulse ETL pipeline."""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3


def current_timestamp():
    """Return the current UTC timestamp."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def initialize_audit_table(db_path: Path):
    """Create the ETL audit table if it does not exist."""

    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(db_path)

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS etl_audit (
                run_id INTEGER PRIMARY KEY AUTOINCREMENT,
                pipeline_name TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                status TEXT NOT NULL
                    CHECK(status IN ('RUNNING', 'SUCCESS', 'FAILED')),
                source_path TEXT,
                output_path TEXT,
                datasets_processed INTEGER NOT NULL DEFAULT 0,
                rows_extracted INTEGER NOT NULL DEFAULT 0,
                rows_accepted INTEGER NOT NULL DEFAULT 0,
                rows_rejected INTEGER NOT NULL DEFAULT 0,
                rows_loaded INTEGER NOT NULL DEFAULT 0,
                duration_seconds REAL,
                error_type TEXT,
                error_message TEXT
            )
        """)

        connection.commit()

    finally:
        connection.close()


def start_run(db_path: Path, source_path=None, output_path=None):
    """Create a new audit record when a pipeline starts."""

    initialize_audit_table(db_path)

    connection = sqlite3.connect(db_path)

    try:
        cursor = connection.execute("""
            INSERT INTO etl_audit (
                pipeline_name,
                started_at,
                status,
                source_path,
                output_path
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            "freshpulse_etl",
            current_timestamp(),
            "RUNNING",
            str(source_path) if source_path is not None else None,
            str(output_path) if output_path is not None else None,
        ))

        connection.commit()
        return cursor.lastrowid

    finally:
        connection.close()


def finish_run(
    db_path: Path,
    run_id: int,
    status: str,
    *,
    datasets_processed=0,
    rows_extracted=0,
    rows_accepted=0,
    rows_rejected=0,
    rows_loaded=0,
    duration_seconds=None,
    error_type=None,
    error_message=None,
):
    """Update an audit record when a pipeline finishes."""

    if status not in {"SUCCESS", "FAILED"}:
        raise ValueError("Status must be SUCCESS or FAILED.")

    initialize_audit_table(db_path)

    connection = sqlite3.connect(db_path)

    try:
        cursor = connection.execute("""
            UPDATE etl_audit
            SET
                finished_at = ?,
                status = ?,
                datasets_processed = ?,
                rows_extracted = ?,
                rows_accepted = ?,
                rows_rejected = ?,
                rows_loaded = ?,
                duration_seconds = ?,
                error_type = ?,
                error_message = ?
            WHERE run_id = ? AND status = 'RUNNING'
        """, (
            current_timestamp(),
            status,
            datasets_processed,
            rows_extracted,
            rows_accepted,
            rows_rejected,
            rows_loaded,
            duration_seconds,
            error_type,
            error_message,
            run_id,
        ))

        if cursor.rowcount != 1:
            raise LookupError(
                f"Active audit run {run_id} was not found."
            )

        connection.commit()

    finally:
        connection.close()