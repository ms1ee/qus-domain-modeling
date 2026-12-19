"""Bulk import of store projects from CSV files based on src/data/template.csv."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Mapping, Tuple, Union

import pandas as pd

from .project_models import Project
from .storage import TEMPLATE_PATH

COLUMN_ALIASES: Dict[str, str] = {
    "store_name": "name",
    "project_name": "name",
    "store": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "circle_type": "business_circle_type",
    "lng": "longitude",
    "lon": "longitude",
    "lat": "latitude",
    "price": "avg_item_price",
    "average_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "exposure_customers": "daily_customers",
    "traffic": "daily_customers",
    "order_conversion_rate": "conversion_rate",
    "conversion": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "ingredient_cost": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "packaging_cost": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labour_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "promotion_cost": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
    "elasticity": "price_elasticity",
    "category_influence": "category_influence_factor",
}

REQUIRED_FIELDS: Tuple[str, ...] = (
    "name",
    "city",
    "area",
    "business_circle_type",
    "longitude",
    "latitude",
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

NUMERIC_FIELDS = {
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
    "subsidy_rate", "price_elasticity", "category_influence_factor",
}

OPTIONAL_DEFAULTS: Dict[str, Any] = {
    "operating_days": 30,
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}

CATEGORY_PREFIX = "category_"


def _normalise_header(header: str) -> str:
    key = str(header).strip().lower().replace(" ", "_").replace("-", "_")
    return COLUMN_ALIASES.get(key, key)


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return str(value).strip() == ""


def _parse_category_text(text: str) -> Dict[str, float]:
    text = text.strip()
    if text.startswith("{"):
        parsed = json.loads(text)
        return {str(k): float(v) for k, v in parsed.items()}
    categories: Dict[str, float] = {}
    for part in text.replace(";", ",").split(","):
        if not part.strip():
            continue
        if ":" not in part:
            raise ValueError(f"invalid category entry '{part}', expected name:ratio")
        name, ratio = part.rsplit(":", 1)
        categories[name.strip()] = float(ratio)
    return categories


def _parse_categories(data: Mapping[str, Any]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    if "categories" in data and not _is_missing(data["categories"]):
        categories.update(_parse_category_text(str(data["categories"])))
    for key, value in data.items():
        if key.startswith(CATEGORY_PREFIX) and not _is_missing(value):
            name = key[len(CATEGORY_PREFIX):].replace("_", " ").strip()
            if name:
                categories[name] = float(value)
    if not categories:
        raise ValueError("no category proportions found (use category_<name> columns or a 'categories' column)")
    total = sum(categories.values())
    if total <= 0:
        raise ValueError("category proportions must be positive")
    if abs(total - 1.0) > 0.01:
        categories = {name: ratio / total for name, ratio in categories.items()}
    return categories


def _row_to_project(row: Mapping[str, Any]) -> Project:
    data: Dict[str, Any] = {}
    for header, value in row.items():
        if header is None:
            continue
        key = _normalise_header(header)
        if key.startswith(CATEGORY_PREFIX) or key == "categories":
            data[key] = value
        elif not _is_missing(value):
            data[key] = value
    for field_name in REQUIRED_FIELDS:
        if field_name not in data or _is_missing(data[field_name]):
            raise ValueError(f"missing value for required column '{field_name}'")

    kwargs: Dict[str, Any] = {}
    for field_name in REQUIRED_FIELDS:
        raw = data[field_name]
        kwargs[field_name] = float(raw) if field_name in NUMERIC_FIELDS else str(raw).strip()
    for field_name, default in OPTIONAL_DEFAULTS.items():
        if field_name in data and not _is_missing(data[field_name]):
            raw = data[field_name]
            kwargs[field_name] = int(float(raw)) if field_name == "operating_days" else float(raw)
        else:
            kwargs[field_name] = default
    kwargs["categories"] = _parse_categories(data)
    return Project(**kwargs)


def import_projects_from_csv(
    path: Union[str, Path] = TEMPLATE_PATH,
) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns a tuple (projects, errors). Rows that fail validation are reported in
    ``errors`` and skipped; the remaining rows are still imported.
    """
    csv_path = Path(path)
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    projects: List[Project] = []
    errors: List[str] = []
    for index, row in enumerate(frame.to_dict(orient="records"), start=2):
        try:
            projects.append(_row_to_project(row))
        except (ValueError, TypeError, KeyError) as exc:
            errors.append(f"row {index}: {exc}")
    return projects, errors
