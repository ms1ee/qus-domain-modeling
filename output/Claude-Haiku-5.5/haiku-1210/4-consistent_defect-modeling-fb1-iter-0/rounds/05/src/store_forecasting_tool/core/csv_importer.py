"""Bulk import of store projects from CSV files (template: src/data/template.csv).

Column headers are matched case-insensitively. Exact aliases are tried first; when no
exact alias exists, a header containing the field name (or an alias) is used. Columns
whose header contains "category" are read as category proportions. Ratio values may be
written as fractions (0.35), percentages (35%), or bare percentages (35).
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

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)

OPTIONAL_FIELDS = (
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)

REQUIRED_NUMERIC_FIELDS = tuple(
    field for field in FIELD_ALIASES if field not in TEXT_FIELDS and field not in OPTIONAL_FIELDS
)


def normalize_header(header) -> str:
    """Lower-case the header and collapse every non-alphanumeric run into one underscore."""
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "_", str(header).strip().lower()).strip("_")


def _find_column(columns: list[str], field: str, used: set[str]) -> str | None:
    aliases = FIELD_ALIASES[field]
    for alias in aliases:
        if alias in columns and alias not in used:
            return alias
    for column in columns:
        if column in used:
            continue
        if any(alias in column for alias in (field,) + aliases):
            return column
    return None


def _map_columns(columns: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for field in FIELD_ALIASES:
        column = _find_column(columns, field, used)
        if column is not None:
            mapping[field] = column
            used.add(column)
    missing = [field for field in REQUIRED_NUMERIC_FIELDS if field not in mapping]
    if missing:
        raise ValueError("CSV is missing required columns: " + ", ".join(missing))
    return mapping


def _to_number(raw: str, label: str, is_ratio: bool = False) -> float:
    text = raw.strip()
    try:
        if text.endswith("%"):
            return float(text[:-1]) / 100.0
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"'{raw}' is not a valid number for {label}") from exc
    if is_ratio and 1.0 < value <= 100.0:
        value = value / 100.0
    return value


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
        values[field] = _to_number(raw, field, field in RATIO_FIELDS)

    categories: dict[str, float] = {}
    for column in category_columns:
        raw = row[column].strip()
        if raw == "":
            continue
        label = re.sub(r"^.*?categor(y|ies)", "", column).strip("_ ") or column
        categories[label] = _to_number(raw, column, True)
    values["categories"] = categories

    extras: dict[str, float] = {}
    for field in OPTIONAL_FIELDS:
        if field in mapping:
            raw = row[mapping[field]].strip()
            if raw != "":
                extras[field] = _to_number(raw, field, field in RATIO_FIELDS)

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
        if "categor" in column and column not in mapped_columns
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
