"""Bulk import of projects from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import math
import re
from pathlib import Path

import pandas as pd

from .constants import DEFAULT_CATEGORIES, DEFAULT_INPUTS, RATE_FIELDS
from .project_models import Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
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
REQUIRED_FIELDS = ("name", "avg_item_price", "daily_customers", "conversion_rate")
CATEGORY_PREFIXES = ("category_", "cat_")

# Accepted header spellings for each canonical field (after normalisation)
FIELD_ALIASES = {
    "name": ["name", "project_name", "store_name", "store", "project"],
    "city": ["city"],
    "area": ["area", "region", "district"],
    "business_circle_type": [
        "business_circle_type", "business_district_type", "business_circle",
        "district_type", "business_type",
    ],
    "longitude": ["longitude", "lon", "lng"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_price", "avg_price", "unit_price", "average_item_price"],
    "daily_customers": ["daily_customers", "daily_customer_flow", "passenger_flow", "daily_traffic", "daily_customer"],
    "conversion_rate": ["conversion_rate", "in_store_conversion_rate", "in_store_conversion"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "ingredient_cost"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio", "packaging_cost"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "monthly_labor", "personnel_cost"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "promotion_cost", "monthly_marketing"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee", "service_fee_rate"],
    "initial_investment": ["initial_investment", "investment", "capital_investment"],
    "platform_subsidy_rate": ["platform_subsidy_rate", "subsidy_rate"],
    "price_elasticity": ["price_elasticity", "elasticity", "price_elasticity_coefficient"],
    "category_influence_factor": ["category_influence_factor", "category_factor"],
}


def _normalize_header(header) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _canonical_map(columns: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for canonical, aliases in FIELD_ALIASES.items():
        for column in columns:
            if column in aliases and canonical not in mapping:
                mapping[canonical] = column
                break
    return mapping


def _to_float(raw, field: str) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if text == "" or text.lower() in ("nan", "none", "null"):
        return None
    is_percent = text.endswith("%")
    value = float(text.replace(",", "").rstrip("%").strip())
    if math.isnan(value):
        return None
    if field in RATE_FIELDS and (is_percent or value > 1.0):
        value /= 100.0
    return value


def import_projects_from_csv(path: str | Path = TEMPLATE_PATH) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Column names are normalised (case and separators are ignored) and matched
    against the template column definitions.  Columns named ``category_<name>``
    provide the category structure.  Missing optional fields fall back to
    industry-typical defaults.

    Returns ``(projects, errors)`` where ``errors`` describes rows that could
    not be imported.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame.columns = [_normalize_header(col) for col in frame.columns]
    mapping = _canonical_map(list(frame.columns))
    category_columns = {
        col: col.split("_", 1)[1] if col.startswith("category_") else col.split("_", 1)[1]
        for col in frame.columns
        if col.startswith(CATEGORY_PREFIXES)
        and col not in mapping.values()
    }

    projects: list[Project] = []
    errors: list[str] = []

    for index, row in frame.iterrows():
        line_no = index + 2  # header is line 1
        try:
            data: dict = {}
            for field in TEXT_FIELDS:
                column = mapping.get(field)
                text = str(row[column]).strip() if column else ""
                data[field] = text
            for field in NUMERIC_FIELDS:
                column = mapping.get(field)
                data[field] = _to_float(row[column], field) if column else None

            for field in REQUIRED_FIELDS:
                if field == "name":
                    if not data["name"]:
                        raise ValueError("missing project name")
                elif data.get(field) is None:
                    raise ValueError(f"missing required value '{field}'")

            for field in TEXT_FIELDS:
                if not data[field] and field != "name":
                    data[field] = str(DEFAULT_INPUTS[field])
            for field in NUMERIC_FIELDS:
                if data[field] is None:
                    data[field] = float(DEFAULT_INPUTS[field])

            categories: dict[str, float] = {}
            for column, cat_name in category_columns.items():
                value = _to_float(row[column], "category")
                if value is not None and value > 0:
                    categories[cat_name] = value
            if categories:
                total = sum(categories.values())
                categories = {k: v / total for k, v in categories.items()}
            else:
                categories = dict(DEFAULT_CATEGORIES)

            projects.append(Project(categories=categories, **data))
        except (ValueError, TypeError) as exc:
            errors.append(f"Line {line_no}: {exc}")

    return projects, errors
