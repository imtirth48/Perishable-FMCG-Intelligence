"""Business-rule and data-quality validation for FreshPulse."""

from pathlib import Path
import argparse

import pandas as pd

from src.database import TABLE_COLUMNS
from pipelines.extract import extract_available


ROOT = Path(__file__).resolve().parents[1]
QUARANTINE_DIR = ROOT / "data" / "quarantine"


# Required fields must never be blank.
REQUIRED = {
    "products": ["product_id", "product_name", "category",
                 "shelf_life_days", "selling_price"],
    "inventory": ["batch_id", "product_id", "store_id",
                  "batch_qty", "received_date", "expiry_date"],
    "sales": ["sale_id", "sale_date", "store_id", "product_id",
              "quantity", "unit_price"],
    "purchase_journey": ["journey_id", "journey_date",
                         "intended_product_id", "purchased_product_id"],
    "consumer_feedback": ["feedback_id", "feedback_date",
                          "product_id", "rating"],
    "waste_events": ["event_date", "batch_id", "product_id", "store_id",
                     "quantity", "reason", "unit_cost", "waste_cost"],
    "surplus_actions": ["created_at", "batch_id", "product_id", "store_id",
                        "action_type", "quantity", "status"],
    "redistribution_partners": ["partner_name", "location"],
    "redistribution_transactions": ["action_id", "partner_id", "batch_id",
                                    "product_id", "store_id", "quantity",
                                    "requested_at", "status"],
}


# column: (minimum, maximum, must_be_integer)
NUMERIC_RULES = {
    "products": {
        "shelf_life_days": (1, None, True),
        "selling_price": (0, None, False),
        "cost_price": (0, None, False),
        "pack_size": (1, None, True),
    },
    "inventory": {
        "batch_qty": (1, None, True),
    },
    "sales": {
        "quantity": (1, None, True),
        "unit_price": (0, None, False),
        "promotion_flag": (0, 1, True),
    },
    "consumer_feedback": {
        "rating": (1, 5, False),
    },
    "waste_events": {
        "quantity": (1, None, True),
        "unit_cost": (0, None, False),
        "waste_cost": (0, None, False),
    },
    "surplus_actions": {
        "quantity": (1, None, True),
        "discount_pct": (0, 100, False),
        "partner_id": (1, None, True),
    },
    "redistribution_partners": {
        "capacity_units": (0, None, True),
        "active": (0, 1, True),
    },
    "redistribution_transactions": {
        "quantity": (1, None, True),
    },
}


DATE_COLUMNS = {
    "inventory": ["received_date", "expiry_date"],
    "sales": ["sale_date"],
    "purchase_journey": ["journey_date"],
    "consumer_feedback": ["feedback_date"],
    "waste_events": ["event_date"],
    "surplus_actions": ["created_at"],
    "redistribution_transactions": [
        "requested_at", "scheduled_pickup", "delivered_at"
    ],
}


PRIMARY_KEYS = {
    "products": "product_id",
    "inventory": "batch_id",
    "sales": "sale_id",
    "purchase_journey": "journey_id",
    "consumer_feedback": "feedback_id",
    "waste_events": "waste_id",
    "surplus_actions": "action_id",
    "redistribution_partners": "partner_id",
    "redistribution_transactions": "transaction_id",
}


ALLOWED_VALUES = {
    "consumer_feedback": {
        "sentiment": {"Positive", "Neutral", "Negative"},
    },
    "surplus_actions": {
        "action_type": {"Markdown", "Transfer", "Donation"},
        "status": {"Planned", "Completed", "Cancelled"},
    },
    "redistribution_transactions": {
        "status": {"Requested", "Scheduled", "Picked up",
                   "Delivered", "Rejected"},
    },
}


# Optional cross-table reference checks.
FOREIGN_KEYS = {
    "inventory": {"product_id": ("products", "product_id")},
    "sales": {"product_id": ("products", "product_id")},
    "purchase_journey": {
        "intended_product_id": ("products", "product_id"),
        "purchased_product_id": ("products", "product_id"),
    },
    "consumer_feedback": {"product_id": ("products", "product_id")},
    "waste_events": {"product_id": ("products", "product_id")},
    "surplus_actions": {
        "product_id": ("products", "product_id"),
        "partner_id": ("redistribution_partners", "partner_id"),
    },
    "redistribution_transactions": {
        "product_id": ("products", "product_id"),
        "partner_id": ("redistribution_partners", "partner_id"),
        "action_id": ("surplus_actions", "action_id"),
    },
}


def validate_dataset(
    dataset_name: str,
    frame: pd.DataFrame,
    reference_data: dict | None = None,
) -> dict:
    """Return accepted rows, rejected rows and validation counts."""

    if dataset_name not in TABLE_COLUMNS:
        raise ValueError(f"Unsupported dataset: {dataset_name}")

    expected = TABLE_COLUMNS[dataset_name]
    missing_columns = [c for c in expected if c not in frame.columns]

    if missing_columns:
        raise ValueError(
            f"{dataset_name} is missing columns: {missing_columns}"
        )

    data = frame[expected].copy().reset_index(drop=True)
    errors = [[] for _ in range(len(data))]
    references = reference_data or {}

    def add_error(mask, message):
        """Attach a validation message to each affected row."""
        for position, failed in enumerate(mask.fillna(False).tolist()):
            if failed:
                errors[position].append(message)

    # 1. Required fields
    for column in REQUIRED.get(dataset_name, []):
        values = data[column].astype("string").str.strip()
        missing = data[column].isna() | values.eq("").fillna(False)
        add_error(missing, f"{column} is required")

    # 2. Unique primary key
    key = PRIMARY_KEYS.get(dataset_name)
    if key:
        duplicates = data[key].duplicated(keep=False)
        add_error(duplicates, f"Duplicate {key}")

    # 3. Numeric rules
    for column, (minimum, maximum, integer_only) in (
        NUMERIC_RULES.get(dataset_name, {}).items()
    ):
        original = data[column]
        present = (
            original.notna()
            & original.astype("string").str.strip().ne("").fillna(False)
        )
        numeric = pd.to_numeric(original, errors="coerce")

        add_error(
            present & numeric.isna(),
            f"{column} must be numeric",
        )

        if minimum is not None:
            add_error(
                present & numeric.notna() & (numeric < minimum),
                f"{column} must be at least {minimum}",
            )

        if maximum is not None:
            add_error(
                present & numeric.notna() & (numeric > maximum),
                f"{column} must be at most {maximum}",
            )

        if integer_only:
            fractional = numeric.notna() & ((numeric % 1) != 0)
            add_error(
                present & fractional,
                f"{column} must be a whole number",
            )

    # 4. Date validation
    parsed_dates = {}

    for column in DATE_COLUMNS.get(dataset_name, []):
        original = data[column]
        present = (
            original.notna()
            & original.astype("string").str.strip().ne("").fillna(False)
        )
        parsed = pd.to_datetime(original, errors="coerce")
        parsed_dates[column] = parsed

        add_error(
            present & parsed.isna(),
            f"{column} contains an invalid date",
        )

    # Inventory cannot expire before it was received.
    if dataset_name == "inventory":
        received = parsed_dates["received_date"]
        expiry = parsed_dates["expiry_date"]

        add_error(
            received.notna() & expiry.notna() & (expiry < received),
            "expiry_date cannot be before received_date",
        )

    # 5. Allowed categorical values
    for column, allowed in ALLOWED_VALUES.get(dataset_name, {}).items():
        values = data[column].astype("string").str.strip()
        invalid = data[column].notna() & ~values.isin(allowed)
        add_error(
            invalid,
            f"{column} must be one of: {sorted(allowed)}",
        )

    # 6. Cross-table reference checks, when parent data is available.
    for column, (parent_table, parent_column) in (
        FOREIGN_KEYS.get(dataset_name, {}).items()
    ):
        parent = references.get(parent_table)

        if parent is None:
            continue

        known_values = set(
            parent[parent_column].dropna().astype(str).str.strip()
        )
        values = data[column].astype("string").str.strip()

        present = data[column].notna() & values.ne("").fillna(False)
        unknown = present & ~values.isin(known_values)

        add_error(
            unknown,
            f"{column} does not match a valid {parent_table} record",
        )

    # Split the records without silently deleting or modifying them.
    rejected_mask = pd.Series([bool(messages) for messages in errors])

    accepted = data.loc[~rejected_mask].copy()
    rejected = data.loc[rejected_mask].copy()

    rejected["_rejection_reason"] = [
        "; ".join(errors[position])
        for position in range(len(data))
        if errors[position]
    ]

    return {
        "valid": accepted,
        "rejected": rejected,
        "total_rows": len(data),
        "accepted_rows": len(accepted),
        "rejected_rows": len(rejected),
    }


def validate_datasets(extracted_data: dict) -> dict:
    """Validate datasets in dependency order."""

    priority = [
        "products",
        "redistribution_partners",
        "inventory",
        "surplus_actions",
        "sales",
        "purchase_journey",
        "consumer_feedback",
        "waste_events",
        "redistribution_transactions",
    ]

    ordered = [
        name for name in priority if name in extracted_data
    ]

    # Include any supported tables not listed in the priority sequence.
    ordered.extend(
        name for name in extracted_data if name not in ordered
    )

    results = {}
    accepted_references = {}

    for dataset_name in ordered:
        result = validate_dataset(
            dataset_name,
            extracted_data[dataset_name],
            reference_data=accepted_references,
        )

        results[dataset_name] = result

        # Only valid parent records can be used for reference checks.
        accepted_references[dataset_name] = result["valid"]

    return results


def main():
    parser = argparse.ArgumentParser(
        description="Validate extracted FreshPulse CSV data."
    )
    parser.add_argument("--source-dir", type=Path, default=None)
    args = parser.parse_args()

    if args.source_dir is None:
        extracted = extract_available()
    else:
        extracted = extract_available(args.source_dir)

    results = validate_datasets(extracted)

    print("\nFreshPulse data-quality report")
    print("=" * 65)

    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)

    total = accepted = rejected = 0

    for name, result in results.items():
        total += result["total_rows"]
        accepted += result["accepted_rows"]
        rejected += result["rejected_rows"]

        print(
            f"{name}: total={result['total_rows']}, "
            f"accepted={result['accepted_rows']}, "
            f"rejected={result['rejected_rows']}"
        )

        if not result["rejected"].empty:
            output_file = QUARANTINE_DIR / f"{name}_rejected.csv"
            result["rejected"].to_csv(output_file, index=False)
            print(f"  Rejected rows saved to: {output_file}")

    print("-" * 65)
    print(
        f"TOTAL: {total} | ACCEPTED: {accepted} | "
        f"REJECTED: {rejected}"
    )


if __name__ == "__main__":
    main()