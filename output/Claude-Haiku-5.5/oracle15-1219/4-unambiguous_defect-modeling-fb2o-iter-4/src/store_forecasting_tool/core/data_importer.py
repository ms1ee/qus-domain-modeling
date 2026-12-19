"""Bulk CSV import of store projects using src/data/template.csv as the template.

Column names are matched case-insensitively (spaces and hyphens become underscores)
against the canonical field names and common aliases. Category proportions are read
either from columns named ``category_<name>`` or from a single ``categories`` column
written as ``name:ratio;name:ratio``. Ratio fields given as percentages (e.g. 35 or
35%) are converted to fractions automatically.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from ..config import TEMPLATE_CSV_PATH
from .project_models import Project, parse_category_text

COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "store_name", "store", "project_name", "shop_name"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "district_type",
        "circle_type",
    ),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price", "average_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic", "exposure"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "instore_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "ingredient_cost_rate"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio", "packaging_cost_rate"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labor", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "marketing", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee", "platform_rate"),
    "initial_investment": ("initial_investment", "investment", "capex"),
}
RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}
REQUIRED_IMPORT_FIELDS = ("avg_item_price", "daily_customers", "conversion_rate")
DEFAULT_BUSINESS_CIRCLE = "general"
CATEGORY_PREFIX = "category_"


def _normalize_column(column) -> str:
    text = str(column).replace("\ufeff", "").strip().lower()
    return re.sub(r"[\s\-]+", "_", text)


def _build_column_map(columns) -> dict[str, str]:
    normalized = {_normalize_column(col): col for col in columns}
    mapping: dict[str, str] = {}
    for field, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[field] = normalized[alias]
                break
    return mapping


def _text(row: pd.Series, columns: dict[str, str], field: str, default: str = "") -> str:
    column = columns.get(field)
    if column is None:
        return default
    value = str(row[column]).strip()
    return value if value else default


def _number(row: pd.Series, columns: dict[str, str], field: str, default: float = 0.0) -> float:
    text = _text(row, columns, field, "")
    if not text:
        if field in REQUIRED_IMPORT_FIELDS:
            raise ValueError(f"missing value for required field '{field}'")
        return default
    is_percent = text.endswith("%")
    cleaned = text.rstrip("%").replace(",", "").strip()
    try:
        value = float(cleaned)
    except ValueError:
        raise ValueError(f"field '{field}' is not numeric: {text!r}") from None
    if is_percent:
        value /= 100.0
    elif field in RATIO_FIELDS and value > 1.0:
        value /= 100.0
    return value


def _categories(row: pd.Series, category_columns, categories_column) -> dict[str, float]:
    result: dict[str, float] = {}
    for column, name in category_columns:
        text = str(row[column]).strip().rstrip("%").strip()
        if not text:
            continue
        try:
            result[name] = float(text)
        except ValueError:
            raise ValueError(f"category '{name}' proportion is not numeric: {text!r}") from None
    if not result and categories_column is not None:
        text = str(row[categories_column]).strip()
        if text:
            result = parse_category_text(text)
    if not result:
        return {"general": 1.0}
    total = sum(result.values())
    if total <= 0:
        raise ValueError("category proportions must add up to a positive value")
    return {name: value / total for name, value in result.items()}


def _row_to_project(row: pd.Series, columns, category_columns, categories_column, position: int) -> Project:
    name = _text(row, columns, "name", "") or f"imported_store_{position}"
    return Project(
        name=name,
        city=_text(row, columns, "city"),
        area=_text(row, columns, "area"),
        business_circle_type=_text(row, columns, "business_circle_type", DEFAULT_BUSINESS_CIRCLE),
        longitude=_number(row, columns, "longitude"),
        latitude=_number(row, columns, "latitude"),
        categories=_categories(row, category_columns, categories_column),
        avg_item_price=_number(row, columns, "avg_item_price"),
        daily_customers=_number(row, columns, "daily_customers"),
        conversion_rate=_number(row, columns, "conversion_rate"),
        ingredient_cost_ratio=_number(row, columns, "ingredient_cost_ratio"),
        packaging_cost_ratio=_number(row, columns, "packaging_cost_ratio"),
        monthly_rent=_number(row, columns, "monthly_rent"),
        monthly_labor_cost=_number(row, columns, "monthly_labor_cost"),
        monthly_marketing_cost=_number(row, columns, "monthly_marketing_cost"),
        commission_rate=_number(row, columns, "commission_rate"),
        platform_fee_rate=_number(row, columns, "platform_fee_rate"),
        initial_investment=_number(row, columns, "initial_investment"),
    )


def _read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="gbk")


def import_projects_from_csv(csv_path: str | Path | None = None) -> tuple[list[Project], list[str]]:
    """Import projects from CSV.

    Returns (projects, errors). Rows that fail validation are skipped and described in errors.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = _read_csv(path)
    columns = _build_column_map(frame.columns)
    category_columns = [
        (col, str(col).strip()[len(CATEGORY_PREFIX):])
        for col in frame.columns
        if _normalize_column(col).startswith(CATEGORY_PREFIX)
        and str(col).strip()[len(CATEGORY_PREFIX):]
    ]
    categories_column = next(
        (col for col in frame.columns if _normalize_column(col) == "categories"), None
    )

    projects: list[Project] = []
    errors: list[str] = []
    for position, (_, row) in enumerate(frame.iterrows(), start=2):
        if all(str(value).strip() == "" for value in row.values):
            continue
        try:
            projects.append(_row_to_project(row, columns, category_columns, categories_column, position))
        except ValueError as exc:
            errors.append(f"line {position}: {exc}")
    return projects, errors
