"""Bulk import of store projects from CSV (template: src/data/template.csv)."""

from __future__ import annotations

import math
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_models import Project

# src/store_forecasting_tool/core/csv_importer.py -> src/data/template.csv
TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": (
        "business_circle_type",
        "business_circle",
        "business_district_type",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "daily_traffic", "exposure"),
    "conversion_rate": ("conversion_rate", "order_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate",),
    "platform_fee_rate": ("platform_fee_rate", "platform_rate"),
    "initial_investment": ("initial_investment", "investment"),
    "subsidy_rate": ("subsidy_rate", "platform_subsidy_rate"),
    "price_elasticity": ("price_elasticity", "elasticity"),
    "category_influence_factor": ("category_influence_factor",),
}

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
)

NUMERIC_DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 0.0,
    "daily_customers": 0.0,
    "conversion_rate": 0.0,
    "ingredient_cost_ratio": 0.0,
    "packaging_cost_ratio": 0.0,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}

CATEGORY_PREFIXES = ("category_", "cat_")
CATEGORY_SUFFIXES = ("_ratio", "_proportion", "_share", "_pct")


def _normalise_column(name: Any) -> str:
    text = str(name).strip().lower()
    for old in (" ", "-", "/", "."):
        text = text.replace(old, "_")
    while "__" in text:
        text = text.replace("__", "_")
    return text.strip("_")


def _parse_float(text: str, field_name: str) -> float:
    cleaned = text.strip().replace(",", "")
    is_percent = cleaned.endswith("%")
    if is_percent:
        cleaned = cleaned[:-1].strip()
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"'{field_name}' is not numeric: {text!r}") from exc
    if not math.isfinite(value):
        raise ValueError(f"'{field_name}' is not finite: {text!r}")
    if is_percent:
        value /= 100.0
    return value


def _pick(row: Dict[str, str], field_name: str) -> Optional[str]:
    for alias in FIELD_ALIASES[field_name]:
        if alias in row and row[alias].strip() != "":
            return row[alias]
    return None


def _extract_categories(row: Dict[str, str], row_number: int) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for column, raw in row.items():
        prefix = next((p for p in CATEGORY_PREFIXES if column.startswith(p)), None)
        if prefix is None or raw.strip() == "":
            continue
        name = column[len(prefix):]
        for suffix in CATEGORY_SUFFIXES:
            if name.endswith(suffix):
                name = name[: -len(suffix)]
                break
        if not name:
            continue
        try:
            value = _parse_float(raw, column)
        except ValueError:
            continue
        if value > 1:
            value /= 100.0
        categories[name] = value
    return categories


def _row_to_project(row: Dict[str, str], row_number: int) -> Project:
    values: Dict[str, Any] = {}
    values["name"] = _pick(row, "name") or f"store_{row_number}"
    values["city"] = _pick(row, "city") or ""
    values["area"] = _pick(row, "area") or ""
    values["business_circle_type"] = _pick(row, "business_circle_type") or ""

    for field_name, default in NUMERIC_DEFAULTS.items():
        raw = _pick(row, field_name)
        if raw is None:
            values[field_name] = default
            continue
        value = _parse_float(raw, field_name)
        if field_name in RATIO_FIELDS and value > 1:
            value /= 100.0
        values[field_name] = value

    values["categories"] = _extract_categories(row, row_number)
    if not values["categories"]:
        values["categories"] = {"main": 1.0}
    return Project(**values)


def import_projects_from_csv(path: Union[str, Path, None] = None) -> List[Project]:
    """Import projects from a CSV file.

    Columns are matched against Project field names (case-insensitive, with
    common aliases). Category columns are named ``category_<name>`` (or
    ``cat_<name>``). Rows that cannot be parsed are skipped with a warning.
    """
    source = Path(path) if path is not None else TEMPLATE_PATH
    if not source.is_file():
        raise FileNotFoundError(f"CSV file not found: {source}")

    frame = pd.read_csv(source, dtype=str, encoding="utf-8-sig")
    frame.columns = [_normalise_column(column) for column in frame.columns]
    frame = frame.fillna("")

    projects: List[Project] = []
    for index, record in enumerate(frame.to_dict(orient="records"), start=1):
        row = {str(key): str(value) for key, value in record.items()}
        try:
            projects.append(_row_to_project(row, index))
        except (ValueError, TypeError) as exc:
            warnings.warn(f"Skipped CSV row {index}: {exc}")
    return projects
