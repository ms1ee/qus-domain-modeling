"""Bulk CSV import of projects using src/data/template.csv as the reference template."""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Dict, List, Optional, Union

import pandas as pd

from .project_models import TEMPLATE_CSV, Project

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type",
                             "business_circle", "district_type"),
    "longitude": ("longitude", "lon", "lng"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_traffic", "daily_customer_flow", "passenger_flow"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "in_store_conversion"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "subsidy_rate": ("subsidy_rate", "platform_subsidy_rate"),
    "price_elasticity": ("price_elasticity", "elasticity"),
    "category_influence": ("category_influence", "category_influence_factor"),
}
REQUIRED_FIELDS = ("name", "avg_item_price", "daily_customers", "conversion_rate",
                   "monthly_rent", "monthly_labor_cost")
DEFAULTS = {
    "city": "",
    "area": "",
    "business_circle_type": "mixed",
    "longitude": 0.0,
    "latitude": 0.0,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.05,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence": 1.0,
}
RATIO_FIELDS = {"conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
                "commission_rate", "platform_fee_rate", "subsidy_rate"}
TEXT_FIELDS = {"name", "city", "area", "business_circle_type"}
_ALL_ALIASES = {alias for aliases in FIELD_ALIASES.values() for alias in aliases}


def _normalize_header(header) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _parse_number(raw) -> Optional[float]:
    if raw is None:
        return None
    if isinstance(raw, float) and math.isnan(raw):
        return None
    text = str(raw).strip().replace(",", "")
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    is_percent = text.endswith("%")
    text = text.rstrip("%").strip()
    value = float(text)
    return value / 100.0 if is_percent else value


def _parse_ratio(raw) -> Optional[float]:
    value = _parse_number(raw)
    if value is None:
        return None
    if value > 1.0:  # e.g. "30" meaning 30%
        value /= 100.0
    return value


def _parse_categories(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in re.split(r"[;|,]", text):
        if ":" in part:
            name, _, value = part.partition(":")
        elif "=" in part:
            name, _, value = part.partition("=")
        else:
            continue
        name = name.strip()
        ratio = _parse_ratio(value)
        if name and ratio is not None and ratio > 0:
            result[name] = ratio
    return result


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import projects from a CSV file; key metrics are mapped to Project fields.

    Column headers are matched case-insensitively against the field names and
    common aliases. Category ratios can be given either as a ``categories``
    column (``main:0.5;drink:0.3;snack:0.2``) or as ``category_<name>`` columns.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df.columns = [_normalize_header(c) for c in df.columns]

    mapping: Dict[str, str] = {}
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in df.columns:
                mapping[field] = alias
                break
    missing = [f for f in REQUIRED_FIELDS if f not in mapping]
    if missing:
        raise ValueError(f"CSV is missing required column(s): {', '.join(missing)}")

    category_cols = [c for c in df.columns
                     if c.startswith("category_") and c not in _ALL_ALIASES]
    has_categories_col = "categories" in df.columns

    projects: List[Project] = []
    for index, row in df.iterrows():
        row_no = index + 2  # header is line 1
        name_raw = str(row[mapping["name"]]).strip() if "name" in mapping else ""
        if not name_raw:
            continue
        kwargs: Dict[str, object] = {}
        for field in FIELD_ALIASES:
            col = mapping.get(field)
            raw = row[col] if col else None
            if field in TEXT_FIELDS:
                text = "" if raw is None else str(raw).strip()
                kwargs[field] = text if text else DEFAULTS.get(field, "")
                continue
            try:
                value = _parse_ratio(raw) if field in RATIO_FIELDS else _parse_number(raw)
            except ValueError as exc:
                raise ValueError(f"Row {row_no}: invalid value for '{field}': {raw}") from exc
            if value is None:
                if field in REQUIRED_FIELDS:
                    raise ValueError(f"Row {row_no}: missing value for '{field}'.")
                value = DEFAULTS[field]
            kwargs[field] = float(value)

        categories: Dict[str, float] = {}
        if has_categories_col:
            categories.update(_parse_categories(str(row["categories"])))
        for col in category_cols:
            try:
                ratio = _parse_ratio(row[col])
            except ValueError:
                ratio = None
            if ratio is not None and ratio > 0:
                categories[col[len("category_"):]] = ratio
        if not categories:
            categories = {"default": 1.0}

        kwargs["name"] = name_raw
        kwargs["daily_customers"] = float(kwargs["daily_customers"])
        projects.append(Project(categories=categories, **kwargs))
    return projects
