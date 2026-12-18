"""Bulk CSV import of projects. Uses src/data/template.csv as the default template."""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from .project_models import Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

FIELD_ALIASES = {
    "name": ["name", "store_name", "project_name", "store", "store_id"],
    "city": ["city"],
    "area": ["area", "region", "district"],
    "business_circle_type": ["business_circle_type", "business_district_type", "business_circle",
                             "district_type", "circle_type", "business_type"],
    "longitude": ["longitude", "lng", "lon"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "avg_price", "unit_price",
                       "customer_unit_price", "average_price"],
    "daily_customers": ["daily_customers", "daily_customer_count", "daily_traffic", "daily_customer_flow"],
    "conversion_rate": ["conversion_rate", "order_conversion_rate", "conversion"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio", "ingredient_cost"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio", "packaging_cost"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "monthly_labor", "salary_cost"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "promotion_cost"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment", "capital_investment"],
    "subsidy_rate": ["subsidy_rate", "platform_subsidy_rate"],
    "price_elasticity": ["price_elasticity", "price_elasticity_coefficient", "elasticity"],
    "category_influence": ["category_influence", "category_influence_factor"],
}

DEFAULTS = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 30.0,
    "daily_customers": 200.0,
    "conversion_rate": 0.3,
    "ingredient_cost_ratio": 0.3,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 60000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.05,
    "platform_fee_rate": 0.1,
    "initial_investment": 500000.0,
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence": 1.0,
}

RATIO_FIELDS = {"conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
                "commission_rate", "platform_fee_rate", "subsidy_rate"}
CATEGORY_PREFIXES = ("category_", "cat_", "ratio_")
DEFAULT_CATEGORIES = {"main": 0.5, "side": 0.3, "beverage": 0.2}


def _normalize_header(header) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _parse_number(text, is_ratio: bool) -> Optional[float]:
    s = str(text).strip().replace(",", "")
    if s == "" or s.lower() in ("nan", "none", "null"):
        return None
    percent = s.endswith("%")
    if percent:
        s = s[:-1].strip()
    try:
        value = float(s)
    except ValueError as exc:
        raise ValueError(f"Cannot parse numeric value '{text}'") from exc
    if percent:
        return value / 100.0
    if is_ratio and value > 1.0:
        return value / 100.0
    return value


def _pick(row: Dict[str, str], field_name: str) -> Optional[str]:
    for alias in FIELD_ALIASES.get(field_name, [field_name]):
        value = row.get(alias)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _parse_categories(row: Dict[str, str]) -> Dict[str, float]:
    cats: Dict[str, float] = {}
    for col, val in row.items():
        for prefix in CATEGORY_PREFIXES:
            if col.startswith(prefix) and len(col) > len(prefix):
                num = _parse_number(val, is_ratio=True)
                if num is not None:
                    cats[col[len(prefix):]] = num
                break
    if not cats:
        text = row.get("categories", "")
        if text and str(text).strip():
            for part in re.split(r"[;|]", str(text)):
                if ":" in part:
                    name, value = part.split(":", 1)
                    num = _parse_number(value, is_ratio=True)
                    if name.strip() and num is not None:
                        cats[name.strip()] = num
    if not cats:
        cats = dict(DEFAULT_CATEGORIES)
    total = sum(cats.values())
    if total > 0 and abs(total - 1.0) > 0.02:
        cats = {k: v / total for k, v in cats.items()}
    return cats


def _row_to_project(row: Dict[str, str], index: int) -> Project:
    values = {}
    for field_name, default in DEFAULTS.items():
        raw = _pick(row, field_name)
        if raw is None:
            values[field_name] = default
        else:
            parsed = _parse_number(raw, is_ratio=field_name in RATIO_FIELDS)
            values[field_name] = default if parsed is None else parsed
    name = _pick(row, "name") or f"imported_store_{index + 1}"
    return Project(
        name=name,
        city=_pick(row, "city") or "Unknown",
        area=_pick(row, "area") or "Unknown",
        business_circle_type=_pick(row, "business_circle_type") or "commercial",
        categories=_parse_categories(row),
        **values,
    )


def import_projects_from_csv(path=TEMPLATE_PATH) -> List[Project]:
    """Read a CSV file and convert each non-empty row into a Project.

    Header names are normalised (case/spacing insensitive) and matched against the
    Project field names and common aliases. Category columns are named
    ``category_<name>`` (or ``cat_<name>``/``ratio_<name>``). Missing values fall
    back to benchmark defaults. Raises ValueError on unparsable numbers.
    """
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df.columns = [_normalize_header(c) for c in df.columns]
    projects: List[Project] = []
    for idx, record in enumerate(df.to_dict(orient="records")):
        row = {k: (v.strip() if isinstance(v, str) else v) for k, v in record.items()}
        if all(str(v).strip() == "" for v in row.values()):
            continue
        try:
            projects.append(_row_to_project(row, idx))
        except ValueError as exc:
            raise ValueError(f"Row {idx + 2}: {exc}") from exc
    return projects
