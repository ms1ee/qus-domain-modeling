"""Bulk CSV import of projects using src/data/template.csv as the template.

Columns are matched case-insensitively with spaces and hyphens normalised to
underscores. Several aliases are accepted per field. Category proportions may be
given as columns prefixed with 'category_' (or 'cat_'), e.g. category_rice,
or as a single 'categories' column containing a JSON object.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from ..core.project_models import Project, NUMERIC_FIELDS
from ..core.validation import validate_project, normalize_categories, RATIO_FIELDS

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name", "store", "shop_name"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type", "business_circle", "business_district_type",
        "business_type", "circle_type",
    ),
    "longitude": ("longitude", "lon", "lng", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price", "customer_unit_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic", "exposure_customers", "customer_flow"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "instore_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "monthly_marketing", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee", "delivery_platform_fee_rate"),
    "initial_investment": ("initial_investment", "investment", "capex"),
}

OPTIONAL_FIELDS = frozenset({
    "name", "city", "area", "business_circle_type", "initial_investment",
    "commission_rate", "platform_fee_rate", "monthly_marketing_cost",
})

CATEGORY_PREFIXES = ("category_", "cat_")


def _normalize_header(header: object) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _parse_number(raw: str, field_name: str) -> float:
    text = raw.strip().replace(",", "")
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1]
    value = float(text)
    if is_percent:
        value /= 100.0
    if field_name in RATIO_FIELDS and value > 1.0:
        # Values such as 35 for 35% are accepted and converted.
        value /= 100.0
    return value


def _parse_ratio(raw: str) -> float:
    text = raw.strip()
    if text.endswith("%"):
        return float(text[:-1]) / 100.0
    value = float(text)
    return value / 100.0 if value > 1.0 else value


def import_projects_from_csv(path: str | Path) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Returns:
        (projects, messages). Messages list skipped rows, validation errors and
        warnings. Only projects without validation errors are returned.
    """
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    df = pd.read_csv(csv_path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    df.columns = [_normalize_header(c) for c in df.columns]

    column_map: dict[str, str] = {}
    missing: list[str] = []
    for field_name, aliases in FIELD_ALIASES.items():
        found = next((a for a in aliases if a in df.columns), None)
        if found is None:
            if field_name not in OPTIONAL_FIELDS:
                missing.append(field_name)
        else:
            column_map[field_name] = found
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    category_columns = [c for c in df.columns if c.startswith(CATEGORY_PREFIXES)]
    has_categories_column = "categories" in df.columns

    projects: list[Project] = []
    messages: list[str] = []

    for row_index, row in df.iterrows():
        row_no = int(row_index) + 2  # header is line 1
        try:
            values: dict[str, object] = {}
            for field_name in FIELD_ALIASES:
                raw = str(row[column_map[field_name]]).strip() if field_name in column_map else ""
                if field_name in NUMERIC_FIELDS:
                    if raw == "":
                        if field_name in OPTIONAL_FIELDS:
                            values[field_name] = 0.0
                            continue
                        raise ValueError(f"'{field_name}' is empty")
                    values[field_name] = _parse_number(raw, field_name)
                else:
                    values[field_name] = raw

            if not values["name"]:
                values["name"] = f"store_{row_no}"

            categories: dict[str, float] = {}
            for col in category_columns:
                raw = str(row[col]).strip()
                if raw == "":
                    continue
                prefix = next(p for p in CATEGORY_PREFIXES if col.startswith(p))
                cat_name = col[len(prefix):].replace("_", " ").strip().title() or col
                categories[cat_name] = _parse_ratio(raw)
            if has_categories_column:
                raw = str(row["categories"]).strip()
                if raw:
                    parsed = json.loads(raw)
                    for k, v in dict(parsed).items():
                        categories[str(k)] = _parse_ratio(str(v))
            if not categories:
                categories = {"General": 1.0}
            else:
                total = sum(categories.values())
                if abs(total - 1.0) > 0.01:
                    messages.append(f"row {row_no}: category proportions normalised (sum was {total:.2f}).")
                categories = normalize_categories(categories)

            project = Project(
                name=str(values["name"]),
                city=str(values["city"]),
                area=str(values["area"]),
                business_circle_type=str(values["business_circle_type"]),
                longitude=float(values["longitude"]),
                latitude=float(values["latitude"]),
                categories=categories,
                avg_item_price=float(values["avg_item_price"]),
                daily_customers=float(values["daily_customers"]),
                conversion_rate=float(values["conversion_rate"]),
                ingredient_cost_ratio=float(values["ingredient_cost_ratio"]),
                packaging_cost_ratio=float(values["packaging_cost_ratio"]),
                monthly_rent=float(values["monthly_rent"]),
                monthly_labor_cost=float(values["monthly_labor_cost"]),
                monthly_marketing_cost=float(values["monthly_marketing_cost"]),
                commission_rate=float(values["commission_rate"]),
                platform_fee_rate=float(values["platform_fee_rate"]),
                initial_investment=float(values["initial_investment"]),
            )
        except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
            messages.append(f"row {row_no}: skipped ({exc}).")
            continue

        errors, warnings = validate_project(project)
        for msg in errors:
            messages.append(f"row {row_no} ({project.name}): error - {msg}")
        for msg in warnings:
            messages.append(f"row {row_no} ({project.name}): warning - {msg}")
        if not errors:
            projects.append(project)
        else:
            messages.append(f"row {row_no} ({project.name}): skipped due to validation errors.")

    return projects, messages
