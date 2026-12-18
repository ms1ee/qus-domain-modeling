"""Bulk import of store projects from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_models import Project, parse_category_text, to_float

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

FIELD_ALIASES = {
    "name": ("name", "store_name", "project_name", "store", "project"),
    "city": ("city",),
    "area": ("area", "region", "area_region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "circle_type",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price", "average_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic", "daily_visitors"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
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
    "category_influence_factor": ("category_influence_factor",),
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
CATEGORY_COLUMN_ALIASES = ("categories", "category_mix")
CATEGORY_PREFIXES = ("category_", "cat_")


def _normalize_header(header: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _cell(row: pd.Series, column: Optional[str]) -> str:
    if column is None:
        return ""
    value = row[column]
    return "" if value is None else str(value).strip()


def _read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="gbk")


def import_projects_from_csv(path: Union[str, Path] = TEMPLATE_PATH) -> List[Project]:
    """Import one project per CSV row.

    Column names are matched case-insensitively with common aliases. Category shares can be given
    as a ``categories`` column (e.g. ``main:0.5;side:0.3``) or as separate ``category_<name>``
    columns. Ratios given as percentages (sum > 1.5) are converted to fractions.
    """
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = _read_csv(csv_path)
    headers = {_normalize_header(col): col for col in frame.columns}

    field_cols: Dict[str, str] = {}
    used = set()
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in headers:
                field_cols[field_name] = headers[alias]
                used.add(headers[alias])
                break

    for required in ("avg_item_price", "daily_customers"):
        if required not in field_cols:
            raise ValueError(f"CSV is missing required column for '{required}'")

    cat_col = None
    for alias in CATEGORY_COLUMN_ALIASES:
        if alias in headers:
            cat_col = headers[alias]
            used.add(cat_col)
            break

    cat_cols: Dict[str, str] = {}
    for norm, original in headers.items():
        if original in used:
            continue
        for prefix in CATEGORY_PREFIXES:
            if norm.startswith(prefix) and len(norm) > len(prefix):
                cat_cols[norm[len(prefix):]] = original
                used.add(original)
                break

    numeric_fields = set(FIELD_ALIASES) - set(TEXT_FIELDS)
    projects: List[Project] = []
    for idx, row in frame.iterrows():
        if all(str(value).strip() == "" for value in row.values):
            continue
        kwargs: Dict[str, Any] = {}
        for field_name, column in field_cols.items():
            raw = _cell(row, column)
            if field_name in numeric_fields:
                try:
                    kwargs[field_name] = to_float(raw)
                except ValueError as exc:
                    raise ValueError(
                        f"row {idx + 2}: invalid number in column '{column}': {raw!r}"
                    ) from exc
            else:
                kwargs[field_name] = raw

        categories: Dict[str, float] = {}
        if cat_col is not None:
            text = _cell(row, cat_col)
            try:
                categories.update(parse_category_text(text))
            except ValueError as exc:
                raise ValueError(f"row {idx + 2}: {exc}") from exc
        for cat_name, column in cat_cols.items():
            raw = _cell(row, column)
            if raw == "":
                continue
            try:
                categories[cat_name] = to_float(raw)
            except ValueError as exc:
                raise ValueError(f"row {idx + 2}: invalid ratio in column '{column}'") from exc
        total = sum(categories.values())
        if total > 1.5:
            categories = {k: v / 100.0 for k, v in categories.items()}
        kwargs["categories"] = categories

        if not kwargs.get("name"):
            kwargs["name"] = f"store_{len(projects) + 1}"
        projects.append(Project(**kwargs))
    return projects
