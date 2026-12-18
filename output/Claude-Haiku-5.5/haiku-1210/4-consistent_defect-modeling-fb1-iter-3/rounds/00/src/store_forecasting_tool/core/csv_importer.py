"""Bulk import of projects from CSV files using src/data/template.csv as the template.

Column headers are matched case-insensitively after normalization, and several common
aliases are accepted. Category proportions may be given as ``category_<name>`` columns
or as a single ``categories`` column such as ``main meal:0.6;drink:0.4``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .paths import TEMPLATE_CSV_PATH
from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    Project,
)
from .validation import normalize_category_ratios, parse_category_spec, validate_project

FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("name", "store_name", "store", "project_name"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type",
                             "business_circle", "district_type"),
    "longitude": ("longitude", "lon", "lng"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "item_price",
                       "unit_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic", "customers"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate",
                        "instore_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "ingredient_cost"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio", "packaging_cost"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor", "salary"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost",
                               "monthly_marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee", "delivery_fee_rate"),
    "initial_investment": ("initial_investment", "investment", "capex"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity": ("price_elasticity", "price_elasticity_coefficient", "elasticity"),
    "category_influence_factor": ("category_influence_factor", "category_factor"),
}

REQUIRED_NUMERIC_FIELDS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
)

OPTIONAL_NUMERIC_DEFAULTS = {
    "longitude": 0.0,
    "latitude": 0.0,
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)


@dataclass
class BulkImport:
    """Result and metadata of a CSV bulk import."""

    csv_file_path: str
    template_path: str
    imported_at: datetime
    projects: List[Project] = field(default_factory=list)
    skipped: List[str] = field(default_factory=list)


def normalize_header(header: Any) -> str:
    """Normalize a CSV header for matching."""
    text = str(header).strip().lower()
    normalized = re.sub(r"[^0-9a-z]+", "_", text).strip("_")
    return normalized or str(header).strip()


def _read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="gbk")


def _to_float(text: str, field_name: str) -> float:
    is_percent = text.endswith("%")
    try:
        value = float(text.rstrip("%").strip().replace(",", ""))
    except ValueError as exc:
        raise ValueError(f"'{field_name}' is not a number: {text!r}") from exc
    return value / 100.0 if is_percent else value


def _row_to_project(row: pd.Series, index: int, field_columns: Dict[str, str],
                    category_columns: List[Tuple[str, str]],
                    categories_column: Optional[str]) -> Project:
    def cell(field_name: str) -> Optional[str]:
        column = field_columns.get(field_name)
        if column is None:
            return None
        value = row[column]
        text = "" if value is None else str(value).strip()
        return text or None

    name = cell("name") or f"store_{index + 1}"
    values: Dict[str, float] = {}
    for field_name in list(REQUIRED_NUMERIC_FIELDS) + list(OPTIONAL_NUMERIC_DEFAULTS):
        text = cell(field_name)
        if text is None:
            if field_name in REQUIRED_NUMERIC_FIELDS:
                raise ValueError(f"missing value for '{field_name}'")
            continue
        number = _to_float(text, field_name)
        if field_name in RATIO_FIELDS and 1 < number <= 100:
            number /= 100.0
        values[field_name] = number

    raw_categories: Dict[str, float] = {}
    for category_name, column in category_columns:
        text = str(row[column]).strip()
        if text and text.lower() != "nan":
            raw_categories[category_name] = _to_float(text, f"category {category_name}")
    if categories_column is not None:
        text = str(row[categories_column]).strip()
        if text:
            raw_categories.update(parse_category_spec(text))
    if raw_categories:
        categories = normalize_category_ratios(raw_categories)
    else:
        categories = {"general": 1.0}

    for field_name, default in OPTIONAL_NUMERIC_DEFAULTS.items():
        values.setdefault(field_name, default)

    return Project(
        name=name,
        city=cell("city") or "",
        area=cell("area") or "",
        business_circle_type=cell("business_circle_type") or "commercial",
        categories=categories,
        **values,
    )


def import_projects_from_csv(csv_path: Optional[Any] = None) -> BulkImport:
    """Import projects from a CSV file. Defaults to the template CSV path."""
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = _read_csv(path)
    column_map = {normalize_header(column): column for column in frame.columns}

    field_columns: Dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in column_map:
                field_columns[field_name] = column_map[alias]
                break

    all_aliases = {alias for aliases in FIELD_ALIASES.values() for alias in aliases}
    category_columns: List[Tuple[str, str]] = []
    for normalized, original in column_map.items():
        if normalized.startswith("category_") and normalized not in all_aliases:
            category_name = normalized[len("category_"):].replace("_", " ")
            category_columns.append((category_name, original))
    categories_column = column_map.get("categories")

    projects: List[Project] = []
    skipped: List[str] = []
    for index, row in frame.iterrows():
        line_number = int(index) + 2  # header is line 1
        try:
            project = _row_to_project(row, int(index), field_columns, category_columns,
                                      categories_column)
        except ValueError as exc:
            skipped.append(f"Row {line_number}: {exc}")
            continue
        errors, _ = validate_project(project)
        if errors:
            skipped.append(f"Row {line_number}: " + "; ".join(errors))
            continue
        projects.append(project)

    return BulkImport(
        csv_file_path=str(path),
        template_path=str(TEMPLATE_CSV_PATH),
        imported_at=datetime.now(),
        projects=projects,
        skipped=skipped,
    )
