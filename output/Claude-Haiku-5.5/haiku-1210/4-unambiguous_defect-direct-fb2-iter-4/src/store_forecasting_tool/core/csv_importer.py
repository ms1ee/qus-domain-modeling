"""Bulk import of projects from CSV files (template: src/data/template.csv)."""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

from .project_models import Project
from .validators import normalize_categories

# core/ -> store_forecasting_tool/ -> src/
TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

COLUMN_ALIASES = {
    "region": "area",
    "area_region": "area",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "average_item_price": "avg_item_price",
    "avg_price": "avg_item_price",
    "daily_customer_flow": "daily_customers",
    "daily_customer": "daily_customers",
    "conversion": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labour_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "lng": "longitude",
    "lon": "longitude",
    "lat": "latitude",
    "investment": "initial_investment",
    "invest": "initial_investment",
    "project_name": "name",
    "store_name": "name",
}

NUMERIC_FIELDS = (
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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)

TEXT_FIELDS = ("city", "area", "business_circle_type")

DEFAULTS = {
    "city": "",
    "area": "",
    "business_circle_type": "residential",
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 35.0,
    "daily_customers": 300.0,
    "conversion_rate": 0.35,
    "ingredient_cost_ratio": 0.33,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 20000.0,
    "monthly_labor_cost": 50000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.05,
    "platform_fee_rate": 0.06,
    "initial_investment": 300000.0,
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}


def _normalize_column(column) -> str:
    text = str(column).strip().lower().replace(" ", "_").replace("-", "_")
    return COLUMN_ALIASES.get(text, text)


def _to_float(value, default: float, is_ratio: bool = False) -> float:
    if value is None:
        return default
    if isinstance(value, float) and math.isnan(value):
        return default
    text = str(value).strip()
    if text == "" or text.lower() == "nan":
        return default
    is_percent = text.endswith("%")
    text = text.rstrip("%").strip()
    try:
        number = float(text)
    except ValueError:
        return default
    if is_percent:
        number /= 100.0
    elif is_ratio and number > 1.0:
        number /= 100.0
    return number


def _extract_categories(row: dict) -> dict:
    categories = {}
    for key, value in row.items():
        if key.startswith("category_"):
            name = key[len("category_"):].replace("_", " ").strip()
            ratio = _to_float(value, 0.0, is_ratio=True)
            if name and ratio > 0:
                categories[name] = ratio
    normalized = normalize_categories(categories)
    return normalized or {"general": 1.0}


def import_projects_from_csv(path=None) -> list[Project]:
    """Import projects from a CSV file. Defaults to the bundled template path.

    Columns named after Project fields are used directly (aliases are
    accepted), ``category_<name>`` columns give the category composition, and
    missing values fall back to industry defaults.
    """
    csv_path = Path(path) if path else TEMPLATE_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    frame.columns = [_normalize_column(column) for column in frame.columns]

    projects: list[Project] = []
    for index, row in enumerate(frame.to_dict("records"), start=1):
        name = str(row.get("name", "")).strip() or f"store_{index}"
        values = {}
        for field_name in NUMERIC_FIELDS:
            values[field_name] = _to_float(
                row.get(field_name),
                DEFAULTS[field_name],
                is_ratio=field_name in RATIO_FIELDS,
            )
        for field_name in TEXT_FIELDS:
            text = str(row.get(field_name, "")).strip()
            values[field_name] = text or DEFAULTS[field_name]

        projects.append(
            Project(
                name=name,
                city=values["city"],
                area=values["area"],
                business_circle_type=values["business_circle_type"],
                longitude=values["longitude"],
                latitude=values["latitude"],
                categories=_extract_categories(row),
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
                platform_subsidy_rate=values["platform_subsidy_rate"],
                price_elasticity=values["price_elasticity"],
                category_influence_factor=values["category_influence_factor"],
            )
        )
    return projects
