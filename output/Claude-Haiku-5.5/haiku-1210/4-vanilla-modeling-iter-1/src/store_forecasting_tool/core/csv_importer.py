"""Bulk CSV import of store projects using src/data/template.csv as the template.

Column headers are matched case-insensitively against known aliases. Category
proportions can be given either as ``category_<name>`` columns or as a single
``categories`` column in the form ``name:ratio;name:ratio``. Missing or invalid
values fall back to documented defaults so that every row becomes a project.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_models import OPTIONAL_DEFAULTS, Project
from .project_storage import DATA_DIR

TEMPLATE_PATH = DATA_DIR / "template.csv"

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "store_name", "store", "project_name"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "daily_traffic", "passenger_flow"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "subsidy_rate": ("subsidy_rate", "platform_subsidy_rate"),
    "price_elasticity": ("price_elasticity", "price_elasticity_coefficient"),
    "category_influence_factor": ("category_influence_factor",),
    "equipment_cost": ("equipment_cost",),
    "depreciation_period_months": ("depreciation_period_months", "depreciation_months"),
}

DEFAULT_VALUES: Dict[str, Any] = {
    "name": "",
    "city": "Unknown",
    "area": "Unknown",
    "business_circle_type": "commercial",
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 35.0,
    "daily_customers": 1200.0,
    "conversion_rate": 0.35,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 60000.0,
    "monthly_marketing_cost": 8000.0,
    "commission_rate": 0.12,
    "platform_fee_rate": 0.05,
    "initial_investment": 300000.0,
    **OPTIONAL_DEFAULTS,
}


def _normalise_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _parse_number(raw: str) -> float:
    text = raw.strip().replace(",", "")
    if text.endswith("%"):
        return float(text[:-1]) / 100.0
    return float(text)


def _convert_field(raw: Optional[str], default: Any) -> Any:
    if raw is None or raw == "":
        return default
    if isinstance(default, str):
        return raw.strip()
    try:
        value = _parse_number(raw)
    except ValueError:
        return default
    if isinstance(default, int):
        return int(round(value))
    return value


def _find_value(record: Dict[str, str], field: str) -> Optional[str]:
    for alias in FIELD_ALIASES.get(field, (field,)):
        value = record.get(alias, "")
        if value:
            return value
    return None


def _extract_categories(record: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}

    for token in re.split(r"[;|]", record.get("categories", "") or ""):
        if ":" not in token:
            continue
        name, ratio = token.split(":", 1)
        try:
            value = _parse_number(ratio)
        except ValueError:
            continue
        if name.strip() and value > 0:
            categories[name.strip()] = value

    for key, raw in record.items():
        if key.startswith("category_") and key != "category_influence_factor" and raw:
            name = key[len("category_"):]
            try:
                value = _parse_number(raw)
            except ValueError:
                continue
            if name and value > 0:
                categories[name] = value

    if not categories:
        categories = {"general": 1.0}
    return categories


def _row_to_project(record: Dict[str, str], row_index: int) -> Project:
    values: Dict[str, Any] = {}
    for field, default in DEFAULT_VALUES.items():
        values[field] = _convert_field(_find_value(record, field), default)

    name = values["name"] or f"imported_store_{row_index + 1}"
    project = Project(
        name=name,
        city=values["city"],
        area=values["area"],
        business_circle_type=values["business_circle_type"],
        longitude=values["longitude"],
        latitude=values["latitude"],
        categories=_extract_categories(record),
        avg_item_price=values["avg_item_price"],
        daily_customers=values["daily_customers"],
        conversion_rate=values["conversion_rate"],
        ingredient_cost_ratio=values["ingredient_cost_ratio"],
        packaging_cost_ratio=values["packaging_cost_ratio"],
        monthly_rent=values["monthly_rent"],
        monthly_labor_cost=values["monthly_labor_cost"],
        monthly_marketing_cost=values["monthly_marketing_cost"],
        commission_rate=values["commission_rate"],
        platform_fee_rate=values["platform_fee_rate"],
        initial_investment=values["initial_investment"],
    )
    for attr in OPTIONAL_DEFAULTS:
        setattr(project, attr, values[attr])
    return project


def import_projects_from_csv(csv_path: Union[str, Path] = TEMPLATE_PATH) -> List[Project]:
    """Import store projects from a CSV file and return them as Project objects.

    Key metrics are extracted automatically from the columns that are present.
    Empty rows are skipped.
    """
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    frame.columns = [_normalise_header(column) for column in frame.columns]

    projects: List[Project] = []
    for row_index, (_, row) in enumerate(frame.iterrows()):
        record = {str(key): str(value).strip() for key, value in row.items()}
        if not any(record.values()):
            continue
        projects.append(_row_to_project(record, row_index))
    return projects
