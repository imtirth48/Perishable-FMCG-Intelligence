"""CSV extraction stage for the FreshPulse ETL pipeline."""

from pathlib import Path
import argparse

import pandas as pd

from src.database import TABLE_COLUMNS


ROOT = Path(__file__).resolve().parents[1]
RAW_DATA_DIR = ROOT / "data" / "raw"


def extract_csv(dataset_name: str, source_dir: Path = RAW_DATA_DIR) -> pd.DataFrame:
    """
    Read one source CSV into a DataFrame.

    Checks:
    - The dataset is supported by FreshPulse.
    - The source file exists.
    - The file is a CSV.
    - The CSV has records.
    - Its columns match the expected table structure.
    """

    if dataset_name not in TABLE_COLUMNS:
        raise ValueError(f"Unsupported dataset: {dataset_name}")

    source_dir = Path(source_dir)
    file_path = source_dir / f"{dataset_name}.csv"

    if not file_path.is_file():
        raise FileNotFoundError(f"Source file not found: {file_path}")

    if file_path.suffix.lower() != ".csv":
        raise ValueError("Only CSV files are supported.")

    try:
        frame = pd.read_csv(file_path)
    except pd.errors.EmptyDataError as exc:
        raise ValueError(f"{file_path.name} is empty or has no header.") from exc

    if frame.empty:
        raise ValueError(f"{file_path.name} contains no data records.")

    expected_columns = TABLE_COLUMNS[dataset_name]
    actual_columns = list(frame.columns)

    missing_columns = [
        column for column in expected_columns
        if column not in actual_columns
    ]

    unexpected_columns = [
        column for column in actual_columns
        if column not in expected_columns
    ]

    if missing_columns or unexpected_columns:
        problems = []

        if missing_columns:
            problems.append(f"Missing columns: {missing_columns}")

        if unexpected_columns:
            problems.append(f"Unexpected columns: {unexpected_columns}")

        raise ValueError(
            f"Invalid structure in {file_path.name}. "
            + " | ".join(problems)
        )

    # Standardise the column order to match the target table.
    frame = frame[expected_columns].copy()

    return frame


def extract_available(source_dir: Path = RAW_DATA_DIR) -> dict:
    """
    Extract every supported CSV file found in the source directory.

    Missing datasets are skipped. At least one CSV must be present.
    """

    source_dir = Path(source_dir)

    if not source_dir.is_dir():
        raise FileNotFoundError(
            f"Raw data directory does not exist: {source_dir}"
        )

    extracted = {}

    for dataset_name in TABLE_COLUMNS:
        file_path = source_dir / f"{dataset_name}.csv"

        if file_path.is_file():
            extracted[dataset_name] = extract_csv(
                dataset_name,
                source_dir
            )

    if not extracted:
        raise FileNotFoundError(
            f"No supported CSV files found in {source_dir}"
        )

    return extracted


def main():
    parser = argparse.ArgumentParser(
        description="Extract FreshPulse source CSV files."
    )

    parser.add_argument(
        "--source-dir",
        type=Path,
        default=RAW_DATA_DIR,
        help="Directory containing source CSV files."
    )

    args = parser.parse_args()

    extracted_data = extract_available(args.source_dir)

    print("\nFreshPulse extraction completed")
    print("-" * 40)

    total_rows = 0

    for dataset_name, frame in extracted_data.items():
        row_count = len(frame)
        total_rows += row_count

        print(
            f"{dataset_name}: "
            f"{row_count} rows, "
            f"{len(frame.columns)} columns"
        )

    print("-" * 40)
    print(f"Total extracted rows: {total_rows}")


if __name__ == "__main__":
    main()