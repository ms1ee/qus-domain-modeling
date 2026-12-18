"""Bulk import of store projects from CSV files (template: src/data/template.csv).

Column headers are matched case-insensitively with spaces/hyphens treated as underscores,
and several common aliases are accepted. Columns whose header starts with "category" are
read as category proportions (the part after "category_" becomes the category name).
Values may be written as fractions (0.35) or percentages (35%).
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from ..config import TEMPLATE_PATH
from .project_models import Project
from .validation import validate_ranges

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "store_name", "store", "project_name"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": ("business_circle_type", "business_district_type", "business_district", "circle_type"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "customer_unit_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_passing_customers", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity_coefficient": ("price_elasticity_coefficient", "price_elasticity"),
    "category_influence_factor": ("category_influence_factor",),
}

OPTIONAL_FIELDS = (
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)

REQUIRED_NUMERIC_FIELDS = tuple(
    field for field in FIELD_ALIASES if field not in TEXT_FIELDS and field not in OPTIONAL_FIELDS
)


def normalize_header(header) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _map_columns(columns: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in columns:
                mapping[field] = alias
                break
    missing = [field for field in REQUIRED_NUMERIC_FIELDS if field not in mapping]
    if missing:
        raise ValueError("CSV is missing required columns: " + ", ".join(missing))
    return mapping


def _to_number(raw: str, label: str) -> float:
    text = raw.strip()
    try:
        if text.endswith("%"):
            return float(text[:-1]) / 100.0
        return float(text)
    except ValueError as exc:
        raise ValueError(f"'{raw}' is not a valid number for {label}") from exc


def _row_to_project(row: pd.Series, mapping: dict[str, str], category_columns: list[str], row_no: int) -> Project:
    values: dict = {}

    name = row[mapping["name"]].strip() if "name" in mapping else ""
    values["name"] = name or f"Imported_store_{row_no}"
    for field in ("city", "area", "business_circle_type"):
        values[field] = row[mapping[field]].strip() if field in mapping else ""

    for field in REQUIRED_NUMERIC_FIELDS:
        raw = row[mapping[field]].strip()
        if raw == "":
            raise ValueError(f"value for {field} is empty")
        values[field] = _to_number(raw, field)

    categories: dict[str, float] = {}
    for column in category_columns:
        raw = row[column].strip()
        if raw == "":
            continue
        label = column[len("category"):].strip("_ ") or "category"
        categories[label] = _to_number(raw, column)
    values["categories"] = categories

    extras: dict[str, float] = {}
    for field in OPTIONAL_FIELDS:
        if field in mapping:
            raw = row[mapping[field]].strip()
            if raw != "":
                extras[field] = _to_number(raw, field)

    project = Project(**values)
    for field, value in extras.items():
        setattr(project, field, value)
    errors = validate_ranges(project)
    if errors:
        raise ValueError(" ".join(errors))
    return project


def import_projects_from_csv(csv_path: Path | str | None = None) -> tuple[list[Project], list[str]]:
    """Import projects from CSV.

    Returns (projects, errors): successfully imported projects and one error message
    per rejected row.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [normalize_header(column) for column in frame.columns]

    mapping = _map_columns(list(frame.columns))
    mapped_columns = set(mapping.values())
    category_columns = [
        column for column in frame.columns
        if column.startswith("category") and column not in mapped_columns
    ]

    projects: list[Project] = []
    errors: list[str] = []
    for index, row in frame.iterrows():
        row_no = int(index) + 2  # header is line 1
        try:
            projects.append(_row_to_project(row, mapping, category_columns, row_no))
        except ValueError as exc:
            errors.append(f"Row {row_no}: {exc}")
    return projects, errors
