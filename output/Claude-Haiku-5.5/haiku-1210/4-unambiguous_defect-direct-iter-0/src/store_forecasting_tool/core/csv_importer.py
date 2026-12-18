"""Bulk CSV import of projects. Uses src/data/template.csv as the import template.

Column names are normalised (lower case, spaces/hyphens -> underscores) and matched
against a list of accepted aliases, so the key metrics are extracted automatically.
Missing values fall back to documented defaults.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from .project_models import TEMPLATE_CSV_PATH, Project

FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("name", "store_name", "project_name", "store", "shop_name"),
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
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "avg_price", "price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic", "passenger_flow"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labour_cost", "personnel_cost"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee", "service_fee_rate"),
    "initial_investment": ("initial_investment", "investment", "capex"),
}

FIELD_DEFAULTS: Dict[str, object] = {
    "city": "Unknown",
    "area": "Unknown",
    "business_circle_type": "residential",
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 35.0,
    "daily_customers": 300.0,
    "conversion_rate": 0.20,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 20000.0,
    "monthly_labor_cost": 40000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.10,
    "platform_fee_rate": 0.03,
    "initial_investment": 500000.0,
}

RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
TEXT_FIELDS = ("city", "area", "business_circle_type")
NUMBER_FIELDS = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)


def normalize_column_name(name: object) -> str:
    return re.sub(r"[\s\-]+", "_", str(name).strip().lower())


def _read_csv(path: Path) -> pd.DataFrame:
    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="gbk")
    frame.columns = [normalize_column_name(c) for c in frame.columns]
    return frame


def _to_float(text: str) -> Optional[float]:
    cleaned = str(text).replace(",", "").replace("%", "").strip()
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _to_rate(text: str) -> Optional[float]:
    number = _to_float(text)
    if number is None:
        return None
    if "%" in str(text) or number > 1.0:
        number /= 100.0
    return number


def _parse_category_text(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", text):
        if ":" not in part and "=" not in part:
            continue
        key, value = re.split(r"[:=]", part, maxsplit=1)
        number = _to_float(value)
        if key.strip() and number is not None and number >= 0:
            result[key.strip()] = number / 100.0 if number > 1.0 else number
    return result


def _pick(row: Dict[str, str], field: str) -> Optional[str]:
    for alias in FIELD_ALIASES[field]:
        value = row.get(alias, "")
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _extract_categories(row: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    if row.get("categories", "").strip():
        categories = _parse_category_text(row["categories"])
    if not categories:
        for key, value in row.items():
            if not key.startswith("category_") or not str(value).strip():
                continue
            label = re.sub(r"_(ratio|share|proportion|pct|percent)$", "", key[len("category_"):])
            number = _to_float(value)
            if number is None or number < 0:
                continue
            categories[label or key] = number / 100.0 if number > 1.0 else number
    return categories or {"general": 1.0}


def _build_project(row: Dict[str, str], index: int) -> Project:
    values: Dict[str, object] = {}
    name = _pick(row, "name") or f"store_{index + 1}"
    for field in TEXT_FIELDS:
        raw = _pick(row, field)
        values[field] = raw if raw else str(FIELD_DEFAULTS[field])
    for field in RATE_FIELDS:
        raw = _pick(row, field)
        number = _to_rate(raw) if raw else None
        values[field] = number if number is not None else float(FIELD_DEFAULTS[field])
    for field in NUMBER_FIELDS:
        raw = _pick(row, field)
        number = _to_float(raw) if raw else None
        values[field] = number if number is not None else float(FIELD_DEFAULTS[field])
    values["daily_customers"] = max(0.0, float(values["daily_customers"]))
    return Project(
        name=name,
        categories=_extract_categories(row),
        **values,
    )


def import_projects_from_csv(path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Read projects from a CSV file (defaults to src/data/template.csv)."""
    csv_path = Path(path) if path else TEMPLATE_CSV_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    frame = _read_csv(csv_path)
    if frame.empty:
        raise ValueError(f"CSV file contains no data rows: {csv_path}")
    projects: List[Project] = []
    for index, record in enumerate(frame.to_dict(orient="records")):
        row = {k: ("" if v is None else str(v)) for k, v in record.items()}
        projects.append(_build_project(row, index))
    return projects
