"""Bulk CSV import of store projects, using src/data/template.csv as the template."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Union

import pandas as pd

from .project_models import (
    DEFAULT_NUMERIC_VALUES,
    NUMERIC_FIELDS,
    RATE_FIELDS,
    TEXT_FIELDS,
    Project,
)

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

HEADER_ALIASES: Dict[str, str] = {
    "store_name": "name",
    "store": "name",
    "project_name": "name",
    "city_name": "city",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "long": "longitude",
    "lat": "latitude",
    "avg_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "daily_visitors": "daily_customers",
    "daily_traffic": "daily_customers",
    "order_conversion_rate": "conversion_rate",
    "conversion": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "ingredient_cost": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "packaging_cost": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labor": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "promotion_cost": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
    "initial_cost": "initial_investment",
    "subsidy_rate": "platform_subsidy_rate",
    "elasticity": "price_elasticity",
    "price_elasticity_coefficient": "price_elasticity",
    "category_factor": "category_influence_factor",
}

DEFAULT_BUSINESS_CIRCLE = "mixed"
_MISSING_TOKENS = {"", "nan", "none", "null", "n/a"}


def _normalize_header(name: str) -> str:
    text = str(name).strip().lower()
    text = re.sub(r"[%()\[\]]", "", text)
    text = re.sub(r"[\s\-/]+", "_", text)
    return text.strip("_")


def _parse_number(raw, field: Optional[str]) -> Optional[float]:
    """Parse a numeric cell. Percent strings and rates given as 0-100 are converted to fractions."""
    text = str(raw).strip() if raw is not None else ""
    if text.lower() in _MISSING_TOKENS:
        return None
    is_percent = "%" in text
    cleaned = re.sub(r"[,%\u00a5\uffe5\s]", "", text)
    try:
        value = float(cleaned)
    except ValueError:
        return None
    if is_percent:
        value /= 100.0
    elif field in RATE_FIELDS and value > 1.0:
        value /= 100.0
    return value


def _parse_categories(row: Dict[str, str]) -> Dict[str, float]:
    """Extract category ratios from category columns or a 'categories' column."""
    cats: Dict[str, float] = {}
    for key, raw in row.items():
        if key in NUMERIC_FIELDS or key in TEXT_FIELDS:
            continue
        if key == "categories":
            for part in re.split(r"[;|]", str(raw)):
                if ":" in part:
                    name, value = part.split(":", 1)
                    number = _parse_number(value, None)
                    if name.strip() and number is not None:
                        cats[name.strip()] = number
            continue
        if key.startswith("category_") or key.startswith("cat_"):
            name = key.split("_", 1)[1]
            if name.endswith("_ratio"):
                name = name[: -len("_ratio")]
            number = _parse_number(raw, None)
            if name and number is not None:
                cats[name] = number
    cats = {k: v for k, v in cats.items() if v > 0}
    if not cats:
        return {"main": 1.0}
    total = sum(cats.values())
    return {k: v / total for k, v in cats.items()}


def _row_to_project(row: Dict[str, str], index: int) -> Project:
    text = {field: str(row.get(field, "") or "").strip() for field in TEXT_FIELDS}
    numbers: Dict[str, float] = {}
    for field in NUMERIC_FIELDS:
        value = _parse_number(row.get(field, ""), field)
        numbers[field] = DEFAULT_NUMERIC_VALUES[field] if value is None else value
    name = text["name"] or f"store_{index:03d}"
    return Project(
        name=name,
        city=text["city"],
        area=text["area"],
        business_circle_type=text["business_circle_type"] or DEFAULT_BUSINESS_CIRCLE,
        categories=_parse_categories(row),
        **numbers,
    )


def import_projects_from_csv(path: Union[str, Path, None] = None) -> List[Project]:
    """Import projects from a CSV file (defaults to the bundled template).

    Column names are matched case-insensitively with common aliases; missing
    metrics fall back to industry default values. Category columns are named
    ``category_<name>_ratio`` (or ``category_<name>``), or given as a
    ``categories`` column such as ``meal:0.6;drink:0.4``.
    """
    csv_path = Path(path) if path else TEMPLATE_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")

    mapping: Dict[str, str] = {}
    for column in frame.columns:
        normalized = _normalize_header(column)
        canonical = HEADER_ALIASES.get(normalized, normalized)
        mapping.setdefault(canonical, column)

    projects: List[Project] = []
    for index, (_, record) in enumerate(frame.iterrows(), start=1):
        row = {canonical: record[column] for canonical, column in mapping.items()}
        if not any(str(v).strip() for v in row.values()):
            continue
        projects.append(_row_to_project(row, index))
    return projects
