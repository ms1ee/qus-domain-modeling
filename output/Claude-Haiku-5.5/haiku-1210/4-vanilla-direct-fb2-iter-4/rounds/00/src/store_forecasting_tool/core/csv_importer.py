"""Bulk CSV import of store projects using the template column layout."""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from .constants import DEFAULT_CATEGORY_INFLUENCE, DEFAULT_PLATFORM_SUBSIDY_RATE, DEFAULT_PRICE_ELASTICITY
from .project_models import Project

FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "store_name", "store", "project_name", "project", "store_id"],
    "city": ["city"],
    "area": ["area", "region", "district", "county"],
    "business_circle_type": ["business_circle_type", "business_circle", "business_district_type",
                             "district_type", "circle_type", "business_district"],
    "longitude": ["longitude", "lng", "lon", "long"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "avg_price", "unit_price",
                       "customer_unit_price", "average_price", "price"],
    "daily_customers": ["daily_customers", "daily_traffic", "traffic", "daily_passenger_flow",
                        "daily_customer_flow", "customers_per_day"],
    "conversion_rate": ["conversion_rate", "in_store_conversion_rate", "conversion"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio",
                              "ingredient_cost"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio", "packaging_cost"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "monthly_labor", "labor",
                           "personnel_cost"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "marketing",
                               "promotion_cost", "monthly_promotion_cost"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee", "delivery_fee_rate"],
    "initial_investment": ["initial_investment", "investment", "capex", "initial_capital"],
    "platform_subsidy_rate": ["platform_subsidy_rate", "subsidy_rate"],
    "price_elasticity": ["price_elasticity", "price_elasticity_coefficient", "elasticity"],
    "category_influence_factor": ["category_influence_factor", "category_influence"],
}

ALIAS_LOOKUP: Dict[str, str] = {
    alias: field for field, aliases in FIELD_ALIASES.items() for alias in aliases
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
RATIO_FIELDS = {
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate", "platform_subsidy_rate",
}
NUMERIC_DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 30.0,
    "daily_customers": 0.0,
    "conversion_rate": 0.3,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE,
}


def _normalize_header(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", header.strip().lower()).strip("_")


def _parse_number(text: str, field: str) -> Optional[float]:
    cleaned = text.strip().replace(",", "")
    if not cleaned:
        return None
    is_percent = cleaned.endswith("%")
    if is_percent:
        cleaned = cleaned[:-1].strip()
    value = float(cleaned)
    if is_percent:
        value /= 100.0
    elif field in RATIO_FIELDS and value > 1:
        value /= 100.0
    return value


def _parse_category_text(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", text):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, value_text = part.split(":", 1)
        elif "=" in part:
            name, value_text = part.split("=", 1)
        else:
            continue
        value = _parse_number(value_text, "category")
        if value is not None and value > 0:
            result[name.strip().lower()] = value
    return result


def import_projects_from_csv(path: Union[str, Path]) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Columns are matched by normalised header name (see ``FIELD_ALIASES``).
    Category columns may be given as ``category_<name>`` / ``cat_<name>``
    columns or as a single ``categories`` column such as ``main:0.5;side:0.5``.
    Missing optional values fall back to defaults.

    Returns ``(projects, errors)``.
    """
    csv_path = Path(path)
    errors: List[str] = []
    projects: List[Project] = []

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    if not rows:
        return [], ["CSV file is empty"]

    headers = [_normalize_header(h) for h in rows[0]]
    column_map: Dict[str, int] = {}
    category_columns: Dict[str, int] = {}
    categories_column: Optional[int] = None

    for idx, header in enumerate(headers):
        if not header:
            continue
        field = ALIAS_LOOKUP.get(header)
        if field is not None:
            column_map.setdefault(field, idx)
        elif header == "categories":
            categories_column = idx
        elif header.startswith("category_") or header.startswith("cat_"):
            category_name = header.split("_", 1)[1]
            if category_name:
                category_columns[category_name] = idx

    def cell(row: List[str], field: str) -> str:
        idx = column_map.get(field)
        if idx is None or idx >= len(row):
            return ""
        return row[idx]

    for line_no, row in enumerate(rows[1:], start=2):
        if not any(value.strip() for value in row):
            continue
        try:
            values: Dict[str, object] = {}
            for field in TEXT_FIELDS:
                values[field] = cell(row, field).strip()
            for field, default in NUMERIC_DEFAULTS.items():
                parsed = _parse_number(cell(row, field), field)
                values[field] = default if parsed is None else parsed

            categories: Dict[str, float] = {}
            for cat_name, idx in category_columns.items():
                if idx < len(row):
                    value = _parse_number(row[idx], "category")
                    if value is not None and value > 0:
                        categories[cat_name] = value
            if categories_column is not None and categories_column < len(row):
                categories.update(_parse_category_text(row[categories_column]))
            if not categories:
                categories = {"main": 1.0}

            if not values["name"]:
                values["name"] = f"store_{line_no}"
            if not values["business_circle_type"]:
                values["business_circle_type"] = "community"

            projects.append(Project(categories=categories, **values))
        except ValueError as exc:
            errors.append(f"line {line_no}: {exc}")

    return projects, errors
