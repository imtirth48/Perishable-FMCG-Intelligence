
"""Load transformed FreshPulse datasets into a separate SQLite warehouse."""

from pathlib import Path
import argparse
import sqlite3

import pandas as pd
import time

from pipelines.audit import start_run, finish_run
from src.database import TABLE_COLUMNS
from pipelines.validate import PRIMARY_KEYS
from pipelines.transform import (
    PROCESSED_DIR,
    INTEGER_COLUMNS,
    FLOAT_COLUMNS,
    DATE_COLUMNS,
    DATETIME_COLUMNS,
    run_pipeline,
)


ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE_DB_PATH = ROOT / "data" / "warehouse.db"


def get_column_type(dataset_name: str, column: str) -> str:
    """Return the SQLite storage type for a dataset column."""

    if column in INTEGER_COLUMNS.get(dataset_name, []):
        return "INTEGER"

    if column in FLOAT_COLUMNS.get(dataset_name, []):
        return "REAL"

    return "TEXT"


def create_table(connection: sqlite3.Connection, dataset_name: str):
    """Create a typed warehouse table with its primary key."""

    if dataset_name not in TABLE_COLUMNS:
        raise ValueError(f"Unsupported dataset: {dataset_name}")

    columns = TABLE_COLUMNS[dataset_name]
    primary_key = PRIMARY_KEYS.get(dataset_name)

    definitions = []

    for column in columns:
        data_type = get_column_type(dataset_name, column)

        if column == primary_key and data_type == "INTEGER":
            definition = f'"{column}" INTEGER PRIMARY KEY'
        elif column == primary_key:
            definition = f'"{column}" TEXT PRIMARY KEY NOT NULL'
        else:
            definition = f'"{column}" {data_type}'

        definitions.append(definition)

    column_sql = ",\n    ".join(definitions)

    create_sql = f"""
        CREATE TABLE IF NOT EXISTS "{dataset_name}" (
            {column_sql}
        )
    """

    connection.execute(create_sql)

    # Guard against an incompatible pre-existing warehouse schema.
    existing_columns = connection.execute(
        f'PRAGMA table_info("{dataset_name}")'
    ).fetchall()

    actual_names = [row[1] for row in existing_columns]

    if actual_names != columns:
        raise RuntimeError(
            f"Warehouse schema mismatch for {dataset_name}. "
            f"Expected {columns}, found {actual_names}."
        )


def to_sqlite_value(
    value,
    dataset_name: str,
    column: str,
):
    """Convert pandas values into SQLite-compatible Python values."""

    if pd.isna(value):
        return None

    if column in DATE_COLUMNS.get(dataset_name, []):
        return pd.Timestamp(value).strftime("%Y-%m-%d")

    if column in DATETIME_COLUMNS.get(dataset_name, []):
        return pd.Timestamp(value).strftime("%Y-%m-%dT%H:%M:%S")

    # Convert NumPy scalar types into native Python types.
    if hasattr(value, "item"):
        value = value.item()

    return value


def load_datasets(
    datasets: dict,
    db_path: Path = WAREHOUSE_DB_PATH,
) -> dict:
    """
    Load transformed datasets using a transactional full refresh.

    Existing records are replaced only for the datasets supplied.
    If any dataset fails, all changes in this load operation roll back.
    """

    if not datasets:
        raise ValueError("No datasets were provided for loading.")

    # Check all datasets before opening the transaction.
    prepared = {}

    for dataset_name, frame in datasets.items():
        if dataset_name not in TABLE_COLUMNS:
            raise ValueError(f"Unsupported dataset: {dataset_name}")

        if not isinstance(frame, pd.DataFrame):
            raise TypeError(
                f"{dataset_name} must be provided as a pandas DataFrame."
            )

        expected = TABLE_COLUMNS[dataset_name]

        missing = [
            column for column in expected
            if column not in frame.columns
        ]

        unexpected = [
            column for column in frame.columns
            if column not in expected
        ]

        if missing or unexpected:
            raise ValueError(
                f"Invalid columns for {dataset_name}. "
                f"Missing: {missing}; unexpected: {unexpected}"
            )

        prepared[dataset_name] = frame[expected].copy()

    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    load_counts = {}

    connection = sqlite3.connect(db_path)

    try:
        # Make the entire set of dataset loads one transaction.
        connection.execute("BEGIN IMMEDIATE")

        for dataset_name, frame in prepared.items():
            create_table(connection, dataset_name)

            # Full refresh for this dataset.
            connection.execute(
                f'DELETE FROM "{dataset_name}"'
            )

            columns = TABLE_COLUMNS[dataset_name]
            column_sql = ", ".join(
                f'"{column}"' for column in columns
            )
            placeholders = ", ".join(["?"] * len(columns))

            insert_sql = (
                f'INSERT INTO "{dataset_name}" '
                f'({column_sql}) VALUES ({placeholders})'
            )

            rows = [
                tuple(
                    to_sqlite_value(value, dataset_name, column)
                    for column, value in zip(columns, row)
                )
                for row in frame.itertuples(index=False, name=None)
            ]

            if rows:
                connection.executemany(insert_sql, rows)

            load_counts[dataset_name] = len(rows)

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

    return load_counts



def run_etl(
    source_dir: Path | None = None,
    output_dir: Path = PROCESSED_DIR,
    db_path: Path = WAREHOUSE_DB_PATH,
) -> dict:
    """Run ETL and automatically record execution metrics."""

    db_path = Path(db_path)

    effective_source = (
        Path(source_dir)
        if source_dir is not None
        else ROOT / "data" / "raw"
    )

    # Create an audit record before starting the pipeline.
    run_id = start_run(
        db_path,
        source_path=effective_source,
        output_path=output_dir,
    )

    start_time = time.perf_counter()

    pipeline_result = None
    load_counts = {}

    try:
        # Run extraction, validation and transformation.
        pipeline_result = run_pipeline(
            source_dir=source_dir,
            output_dir=output_dir,
        )

        validation_results = pipeline_result["validation"]

        # Load transformed datasets into the warehouse.
        load_counts = load_datasets(
            pipeline_result["transformed"],
            db_path=db_path,
        )

        # Calculate execution metrics.
        rows_extracted = sum(
            result["total_rows"]
            for result in validation_results.values()
        )

        rows_accepted = sum(
            result["accepted_rows"]
            for result in validation_results.values()
        )

        rows_rejected = sum(
            result["rejected_rows"]
            for result in validation_results.values()
        )

        rows_loaded = sum(load_counts.values())

        duration = round(
            time.perf_counter() - start_time,
            3,
        )

        # Mark this execution as successful.
        finish_run(
            db_path,
            run_id,
            "SUCCESS",
            datasets_processed=len(validation_results),
            rows_extracted=rows_extracted,
            rows_accepted=rows_accepted,
            rows_rejected=rows_rejected,
            rows_loaded=rows_loaded,
            duration_seconds=duration,
        )

        return {
            **pipeline_result,
            "loaded_rows": load_counts,
            "warehouse_path": db_path,
            "audit_run_id": run_id,
        }

    except Exception as exc:

        # Capture any metrics available before the failure.
        validation_results = (
            pipeline_result.get("validation", {})
            if pipeline_result else {}
        )

        rows_extracted = sum(
            result["total_rows"]
            for result in validation_results.values()
        )

        rows_accepted = sum(
            result["accepted_rows"]
            for result in validation_results.values()
        )

        rows_rejected = sum(
            result["rejected_rows"]
            for result in validation_results.values()
        )

        duration = round(
            time.perf_counter() - start_time,
            3,
        )

        # Record the failed execution.
        finish_run(
            db_path,
            run_id,
            "FAILED",
            datasets_processed=len(validation_results),
            rows_extracted=rows_extracted,
            rows_accepted=rows_accepted,
            rows_rejected=rows_rejected,
            rows_loaded=sum(load_counts.values()),
            duration_seconds=duration,
            error_type=type(exc).__name__,
            error_message=str(exc),
        )

        # Preserve the original pipeline exception.
        raise



def main():
    parser = argparse.ArgumentParser(
        description="Run the complete FreshPulse ETL pipeline."
    )

    parser.add_argument(
        "--source-dir",
        type=Path,
        default=None,
        help="Directory containing source CSV files.",
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROCESSED_DIR,
        help="Directory for transformed CSV outputs.",
    )

    parser.add_argument(
        "--database",
        type=Path,
        default=WAREHOUSE_DB_PATH,
        help="SQLite warehouse database path.",
    )

    args = parser.parse_args()

    result = run_etl(
        source_dir=args.source_dir,
        output_dir=args.output_dir,
        db_path=args.database,
    )

    print("\nFreshPulse ETL pipeline completed")
    print("=" * 60)

    total_loaded = 0

    for dataset_name, stats in result["validation"].items():
        loaded = result["loaded_rows"][dataset_name]
        total_loaded += loaded

        print(
            f"{dataset_name}: "
            f"source={stats['total_rows']}, "
            f"accepted={stats['accepted_rows']}, "
            f"rejected={stats['rejected_rows']}, "
            f"loaded={loaded}"
        )

    print("-" * 60)
    print(f"Total records loaded: {total_loaded}")
    print(f"Warehouse database: {result['warehouse_path']}")


if __name__ == "__main__":
    main()
