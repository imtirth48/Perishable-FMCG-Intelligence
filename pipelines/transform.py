
"""Transformation stage for the FreshPulse ETL pipeline."""

from pathlib import Path
import argparse

import pandas as pd

from src.database import TABLE_COLUMNS
from pipelines.extract import extract_available
from pipelines.validate import validate_datasets, QUARANTINE_DIR


ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = ROOT / "data" / "processed"


# Columns containing text or identifiers.
TEXT_COLUMNS = {
    "products": [
        "product_id", "product_name", "category", "brand", "unit",
    ],
    "inventory": ["batch_id", "product_id", "store_id"],
    "sales": ["store_id", "product_id"],
    "purchase_journey": [
        "intended_product_id", "purchased_product_id",
        "switch_reason", "store_id",
    ],
    "consumer_feedback": [
        "product_id", "comment", "sentiment", "aspect",
    ],
    "waste_events": [
        "batch_id", "product_id", "store_id", "reason", "notes",
    ],
    "surplus_actions": [
        "batch_id", "product_id", "store_id", "action_type",
        "target_store", "notes",
    ],
    "redistribution_partners": [
        "partner_name", "contact_person", "phone", "email",
        "location", "accepted_categories",
    ],
    "redistribution_transactions": [
        "batch_id", "product_id", "store_id", "status", "notes",
    ],
}


# Numeric columns that should contain whole numbers.
INTEGER_COLUMNS = {
    "products": ["shelf_life_days", "pack_size"],
    "inventory": ["batch_qty"],
    "sales": ["sale_id", "quantity", "promotion_flag"],
    "purchase_journey": ["journey_id"],
    "consumer_feedback": ["feedback_id"],
    "waste_events": ["waste_id", "quantity"],
    "surplus_actions": ["action_id", "quantity", "partner_id"],
    "redistribution_partners": ["partner_id", "capacity_units", "active"],
    "redistribution_transactions": [
        "transaction_id", "action_id", "partner_id", "quantity",
    ],
}


# Numeric columns that can contain decimal values.
FLOAT_COLUMNS = {
    "products": ["selling_price", "cost_price"],
    "sales": ["unit_price"],
    "consumer_feedback": ["rating"],
    "waste_events": ["unit_cost", "waste_cost"],
    "surplus_actions": ["discount_pct"],
}


# Calendar dates.
DATE_COLUMNS = {
    "inventory": ["received_date", "expiry_date"],
    "sales": ["sale_date"],
    "purchase_journey": ["journey_date"],
    "consumer_feedback": ["feedback_date"],
    "waste_events": ["event_date"],
}


# Timestamps, where time information may also be present.
DATETIME_COLUMNS = {
    "surplus_actions": ["created_at"],
    "redistribution_transactions": [
        "requested_at", "scheduled_pickup", "delivered_at",
    ],
}


def _clean_text(series):
    """Trim text, collapse repeated whitespace and preserve nulls."""
    values = series.astype("string")
    values = values.str.replace(r"\s+", " ", regex=True)
    values = values.str.strip()
    return values.mask(values.eq(""), pd.NA)


def _clean_numeric(series, integer=False):
    """Convert numeric strings into nullable numeric types."""
    values = series.astype("string").str.strip()
    values = values.mask(values.eq(""), pd.NA)

    numeric = pd.to_numeric(values, errors="raise")

    if integer:
        return numeric.astype("Int64")

    return numeric.astype("Float64")


def _clean_dates(series):
    """Parse date values into pandas datetime values."""
    values = series.astype("string").str.strip()
    values = values.mask(values.eq(""), pd.NA)

    return pd.to_datetime(values, errors="raise")


def transform_dataset(dataset_name: str, frame: pd.DataFrame) -> pd.DataFrame:
    """
    Standardise one validated dataset.

    The function does not modify the original DataFrame.
    """

    if dataset_name not in TABLE_COLUMNS:
        raise ValueError(f"Unsupported dataset: {dataset_name}")

    expected = TABLE_COLUMNS[dataset_name]

    missing = [column for column in expected if column not in frame.columns]

    if missing:
        raise ValueError(
            f"{dataset_name} is missing columns: {missing}"
        )

    transformed = frame[expected].copy().reset_index(drop=True)

    # 1. Clean text.
    for column in TEXT_COLUMNS.get(dataset_name, []):
        transformed[column] = _clean_text(transformed[column])

    # 2. Convert whole-number columns.
    for column in INTEGER_COLUMNS.get(dataset_name, []):
        transformed[column] = _clean_numeric(
            transformed[column],
            integer=True,
        )

    # 3. Convert decimal-number columns.
    for column in FLOAT_COLUMNS.get(dataset_name, []):
        transformed[column] = _clean_numeric(
            transformed[column],
            integer=False,
        )

    # 4. Standardise calendar dates.
    for column in DATE_COLUMNS.get(dataset_name, []):
        transformed[column] = _clean_dates(transformed[column])

    # 5. Standardise timestamps.
    for column in DATETIME_COLUMNS.get(dataset_name, []):
        transformed[column] = _clean_dates(transformed[column])

    return transformed


def transform_datasets(validation_results: dict) -> dict:
    """Transform only accepted records from validation results."""

    transformed = {}

    for dataset_name, result in validation_results.items():
        if "valid" not in result:
            raise ValueError(
                f"Validation result for {dataset_name} has no valid dataset."
            )

        transformed[dataset_name] = transform_dataset(
            dataset_name,
            result["valid"],
        )

    return transformed


def write_processed_datasets(
    datasets: dict,
    output_dir: Path = PROCESSED_DIR,
) -> dict:
    """Write transformed datasets as CSV files."""

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    output_paths = {}

    for dataset_name, frame in datasets.items():
        export_frame = frame.copy()

        # Write dates in consistent ISO formats.
        for column in DATE_COLUMNS.get(dataset_name, []):
            export_frame[column] = (
                export_frame[column].dt.strftime("%Y-%m-%d")
            )

        for column in DATETIME_COLUMNS.get(dataset_name, []):
            export_frame[column] = (
                export_frame[column].dt.strftime("%Y-%m-%dT%H:%M:%S")
            )

        output_file = output_dir / f"{dataset_name}.csv"
        export_frame.to_csv(output_file, index=False)

        output_paths[dataset_name] = output_file

    return output_paths


def run_pipeline(
    source_dir: Path | None = None,
    output_dir: Path = PROCESSED_DIR,
) -> dict:
    """Run extraction, validation, transformation and output writing."""

    if source_dir is None:
        extracted = extract_available()
    else:
        extracted = extract_available(Path(source_dir))

    validation_results = validate_datasets(extracted)

    # Save rejected records separately.
    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)

    for dataset_name, result in validation_results.items():
        if not result["rejected"].empty:
            rejected_file = (
                QUARANTINE_DIR / f"{dataset_name}_rejected.csv"
            )
            result["rejected"].to_csv(rejected_file, index=False)

    transformed = transform_datasets(validation_results)

    output_paths = write_processed_datasets(
        transformed,
        output_dir,
    )

    return {
        "validation": validation_results,
        "transformed": transformed,
        "output_paths": output_paths,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Run the FreshPulse ETL transformation pipeline."
    )

    parser.add_argument("--source-dir", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=PROCESSED_DIR)

    args = parser.parse_args()

    result = run_pipeline(
        source_dir=args.source_dir,
        output_dir=args.output_dir,
    )

    print("\nFreshPulse ETL pipeline completed")
    print("=" * 60)

    total = accepted = rejected = 0

    for name, stats in result["validation"].items():
        total += stats["total_rows"]
        accepted += stats["accepted_rows"]
        rejected += stats["rejected_rows"]

        print(
            f"{name}: total={stats['total_rows']}, "
            f"accepted={stats['accepted_rows']}, "
            f"rejected={stats['rejected_rows']}, "
            f"transformed={len(result['transformed'][name])}"
        )

    print("-" * 60)
    print(
        f"TOTAL: {total} | ACCEPTED: {accepted} | "
        f"REJECTED: {rejected}"
    )
    print(f"Processed files saved to: {args.output_dir}")


if __name__ == "__main__":
    main()
