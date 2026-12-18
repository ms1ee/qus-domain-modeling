"""Bulk CSV import of store projects. The template is src/data/template.csv.

Expected columns (case-insensitive; common aliases are accepted):
  name, city, area (or region), business_circle_type (or business_district_type),
  longitude, latitude, avg_item_price, daily_customers, conversion_rate,
  ingredient_cost_ratio, packaging_cost_ratio, monthly_rent, monthly_labor_cost,
  monthly_marketing_cost, commission_rate, platform_fee_rate, initial_investment.
Category proportions come either from a 'categories' column formatted as
"Name:ratio;Name:ratio" or from one column per category named "category_<Name>".
Ratios may be written as fractions (0.35) or percentages (35%).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import NUMERIC_FIELDS, Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "store_name"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type", "business_circle"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "order_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}


def parse_ratio(text: Any) -> float:
    """Parse a ratio written as a fraction, a number up to 100, or a percentage."""
    cleaned = str(text).strip().replace(",", "")
    if not cleaned:
        raise ValueError("ratio value is empty")
    is_percent = "%" in cleaned
    try:
        value = float(cleaned.replace("%", ""))
    except ValueError as exc:
        raise ValueError(f"invalid ratio '{text}'") from exc
    if is_percent:
        value /= 100.0
    elif value > 1.0:
        value /= 100.0
    return value


def parse_category_text(text: str) -> dict[str, float]:
    """Parse 'Name:ratio;Name:ratio' (separators ; | , are accepted)."""
    categories: dict[str, float] = {}
    for chunk in re.split(r"[;|,]", text):
        if not chunk.strip():
            continue
        parts = re.split(r"[:=]", chunk, maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"invalid category entry '{chunk.strip()}', use Name:ratio")
        name = parts[0].strip()
        if not name:
            raise ValueError(f"category name is empty in '{chunk.strip()}'")
        categories[name] = categories.get(name, 0.0) + parse_ratio(parts[1])
    if not categories:
        raise ValueError("no category proportions were given")
    return categories


def _resolve_columns(columns: list[str]) -> dict[str, str]:
    normalized = {column.strip().lower(): column for column in columns}
    mapping: dict[str, str] = {}
    missing: list[str] = []
    for field_name, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[field_name] = normalized[alias]
                break
        else:
            missing.append(field_name)
    if missing:
        raise ValueError("CSV is missing required columns: " + ", ".join(missing))
    return mapping


def _parse_number(text: str, field_name: str) -> float:
    cleaned = text.strip().replace(",", "")
    if not cleaned:
        raise ValueError(f"'{field_name}' is empty")
    if field_name in RATE_FIELDS:
        return parse_ratio(cleaned)
    try:
        return float(cleaned.replace("%", ""))
    except ValueError as exc:
        raise ValueError(f"'{field_name}' is not a number: '{text}'") from exc


def _collect_categories(row: pd.Series, categories_column: str | None, category_columns: list[str]) -> dict[str, float]:
    categories: dict[str, float] = {}
    if categories_column:
        text = str(row[categories_column]).strip()
        if text:
            categories.update(parse_category_text(text))
    for column in category_columns:
        raw = str(row[column]).strip()
        if not raw:
            continue
        name = column.strip()[len("category_"):].strip()
        if not name:
            continue
        categories[name] = categories.get(name, 0.0) + parse_ratio(raw)
    if not categories:
        raise ValueError("no category proportions found")
    return categories


def _row_to_project(
    row: pd.Series,
    mapping: dict[str, str],
    categories_column: str | None,
    category_columns: list[str],
) -> Project:
    values: dict[str, Any] = {}
    for field_name in TEXT_FIELDS:
        text = str(row[mapping[field_name]]).strip()
        if not text:
            raise ValueError(f"'{field_name}' is empty")
        values[field_name] = text
    for field_name in NUMERIC_FIELDS:
        values[field_name] = _parse_number(str(row[mapping[field_name]]), field_name)
    values["categories"] = _collect_categories(row, categories_column, category_columns)
    return Project(**values)


def import_projects_from_csv(path: str | Path | None = None) -> list[Project]:
    """Import projects from a CSV file (defaults to src/data/template.csv).

    Key metrics are extracted into Project objects; all row errors are reported together.
    """
    csv_path = Path(path) if path else TEMPLATE_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    mapping = _resolve_columns(list(df.columns))

    normalized = {column.strip().lower(): column for column in df.columns}
    categories_column = normalized.get("categories") or normalized.get("category")
    category_columns = [c for c in df.columns if c.strip().lower().startswith("category_")]

    projects: list[Project] = []
    errors: list[str] = []
    for position, (_, row) in enumerate(df.iterrows()):
        row_no = position + 2  # header is line 1
        if all(str(value).strip() == "" for value in row.values):
            continue
        try:
            projects.append(_row_to_project(row, mapping, categories_column, category_columns))
        except ValueError as exc:
            errors.append(f"row {row_no}: {exc}")
    if errors:
        raise ValueError("CSV import failed:\n" + "\n".join(errors))
    return projects
