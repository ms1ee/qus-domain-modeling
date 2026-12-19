"""Bulk CSV import of store projects (template: src/data/template.csv)."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .benchmarks import (
    CATEGORY_DEFAULT_MIX,
    DEFAULT_CSV_TEXT,
    DEFAULT_CSV_VALUES,
    RATIO_FIELDS,
)
from .project_models import Project

COLUMN_ALIASES = {
    "name": ("name", "store_name", "project_name", "store", "project"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "circle_type",
        "business_type",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price", "average_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic", "daily_passenger_flow"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor", "personnel_cost"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "subsidy_rate": ("subsidy_rate", "platform_subsidy_rate"),
    "price_elasticity": ("price_elasticity", "price_elasticity_coefficient"),
    "category_influence_factor": ("category_influence_factor",),
}

KNOWN_COLUMNS = {alias for aliases in COLUMN_ALIASES.values() for alias in aliases}
CATEGORY_PREFIXES = ("category_", "cat_")


def _normalize_header(header: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _to_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() == "nan" else text


def _to_number(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "")
    if not text or text.lower() == "nan":
        return None
    percent = text.endswith("%")
    if percent:
        text = text[:-1].strip()
    try:
        number = float(text)
    except ValueError:
        return None
    if math.isnan(number):
        return None
    return number / 100.0 if percent else number


def _read_table(csv_path: Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [_normalize_header(c) for c in df.columns]
    return df


def _resolve_columns(columns: List[str]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for field_name, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in columns:
                mapping[field_name] = alias
                break
    return mapping


def _category_columns(columns: List[str]) -> Dict[str, str]:
    result: Dict[str, str] = {}
    for col in columns:
        for prefix in CATEGORY_PREFIXES:
            if col.startswith(prefix):
                key = col[len(prefix):]
                if key and col not in KNOWN_COLUMNS:
                    result[key] = col
                break
    return result


def _row_to_project(row: pd.Series, index: int, mapping: Dict[str, str], category_cols: Dict[str, str]) -> Project:
    def raw(field_name: str) -> str:
        col = mapping.get(field_name)
        return _to_text(row[col]) if col else ""

    values: Dict[str, Any] = {"name": raw("name") or f"store_{index + 1}"}
    for field_name, default in DEFAULT_CSV_TEXT.items():
        values[field_name] = raw(field_name) or default

    for field_name, default in DEFAULT_CSV_VALUES.items():
        number = _to_number(raw(field_name))
        if number is None:
            number = float(default)
        if field_name in RATIO_FIELDS and number > 1.0:
            number /= 100.0
        values[field_name] = number

    categories: Dict[str, float] = {}
    for key, col in category_cols.items():
        number = _to_number(_to_text(row[col]))
        if number is None or number <= 0:
            continue
        if number > 1.0:
            number /= 100.0
        categories[key] = number
    if not categories:
        categories = dict(CATEGORY_DEFAULT_MIX)
    total = sum(categories.values())
    values["categories"] = {k: v / total for k, v in categories.items()}

    return Project(**values)


def import_projects_from_csv(csv_path: Union[str, Path]) -> List[Project]:
    """Import projects from a CSV file. Missing optional metrics use benchmark defaults."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    df = _read_table(path)
    columns = list(df.columns)
    mapping = _resolve_columns(columns)
    category_cols = _category_columns(columns)

    projects: List[Project] = []
    for index, (_, row) in enumerate(df.iterrows()):
        if not any(_to_text(v) for v in row.values):
            continue
        projects.append(_row_to_project(row, index, mapping, category_cols))

    if not projects:
        raise ValueError(f"No usable data rows found in {path}")
    return projects


def extract_key_metrics(projects: List[Project]) -> List[Dict[str, Any]]:
    """Extract the key metrics of imported projects for summary display."""
    return [
        {
            "name": p.name,
            "city": p.city,
            "business_circle_type": p.business_circle_type,
            "avg_item_price": p.avg_item_price,
            "daily_customers": p.daily_customers,
            "conversion_rate": p.conversion_rate,
            "ingredient_cost_ratio": p.ingredient_cost_ratio,
            "monthly_rent": p.monthly_rent,
            "monthly_labor_cost": p.monthly_labor_cost,
            "initial_investment": p.initial_investment,
        }
        for p in projects
    ]
