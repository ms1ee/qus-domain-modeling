"""Bulk CSV import of store projects using the template format."""
from __future__ import annotations

import json
import re
from dataclasses import fields, MISSING
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_models import Project, RANGE_LIMITS

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type", "business_district_type", "business_circle", "district_type"
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_passenger_flow", "daily_traffic", "customers_per_day"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "instore_conversion"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "monthly_marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee", "delivery_fee_rate"),
    "initial_investment": ("initial_investment", "investment"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity": ("price_elasticity", "elasticity"),
    "category_influence_factor": ("category_influence_factor", "category_factor"),
}

_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
_TEXT_DEFAULTS = {"city": "", "area": "", "business_circle_type": "mixed"}
_DATACLASS_DEFAULTS = {
    f.name: f.default for f in fields(Project) if f.default is not MISSING
}


def _normalize_column(name: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(name).strip().lower())


def _lookup(values: Dict[str, Any], aliases: tuple) -> Optional[str]:
    for alias in aliases:
        if alias in values and str(values[alias]).strip() != "":
            return str(values[alias]).strip()
    return None


def _to_float(raw: str, field: str, row_no: int) -> float:
    text = raw.strip()
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"Row {row_no}: '{field}' must be numeric, got {raw!r}.")
    return value / 100.0 if is_percent else value


def _extract_categories(values: Dict[str, Any], row_no: int) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for key, raw in values.items():
        for prefix in ("category_", "cat_"):
            if key.startswith(prefix) and str(raw).strip() != "":
                categories[key[len(prefix):]] = _to_float(str(raw), key, row_no)
                break
    if not categories:
        raw_json = str(values.get("categories", "")).strip()
        if raw_json:
            try:
                data = json.loads(raw_json)
                categories = {str(k): float(v) for k, v in data.items()}
            except (ValueError, TypeError, AttributeError):
                raise ValueError(f"Row {row_no}: 'categories' must be a JSON object.")
    return categories


def import_projects_from_csv(csv_path: Union[str, Path]) -> List[Project]:
    """Import projects from a CSV file; key metrics are extracted automatically.

    Column names are matched case-insensitively against the field names and
    common aliases. Category shares are read from columns named
    ``category_<name>`` (or ``cat_<name>``) or from a JSON ``categories`` column.
    Missing optional values fall back to defaults.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    df = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    df.columns = [_normalize_column(c) for c in df.columns]

    projects: List[Project] = []
    for idx, row in df.iterrows():
        row_no = int(idx) + 2  # header is line 1
        values = {k: row[k] for k in df.columns}
        kwargs: Dict[str, Any] = {}

        for field_name, aliases in FIELD_ALIASES.items():
            raw = _lookup(values, aliases)
            if field_name in _TEXT_FIELDS:
                if raw is None:
                    kwargs[field_name] = _TEXT_DEFAULTS.get(field_name, "")
                else:
                    kwargs[field_name] = raw
            elif field_name in RANGE_LIMITS:
                if raw is None:
                    kwargs[field_name] = float(_DATACLASS_DEFAULTS.get(field_name, 0.0))
                else:
                    kwargs[field_name] = _to_float(raw, field_name, row_no)

        if kwargs.get("name") in (None, ""):
            kwargs["name"] = f"{path.stem}_{row_no - 1}"

        categories = _extract_categories(values, row_no)
        kwargs["categories"] = categories

        projects.append(Project(**kwargs))
    return projects
