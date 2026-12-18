"""CSV bulk import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    Project,
    parse_category_text,
    parse_ratio,
)

COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "store_name", "project_name", "store"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": ("business_circle_type", "business_district_type", "business_circle", "circle_type"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "categories": ("categories", "category_composition", "category_mix"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_customers", "daily_passenger_flow", "daily_traffic", "daily_customer_flow"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labour_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity": ("price_elasticity", "price_elasticity_coefficient"),
    "category_influence_factor": ("category_influence_factor",),
}

REQUIRED_IMPORT_FIELDS = (
    "name", "city", "area", "business_circle_type", "longitude", "latitude",
    "avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio",
    "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost", "monthly_marketing_cost",
    "commission_rate", "platform_fee_rate", "initial_investment",
)

NUMERIC_IMPORT_FIELDS = (
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
    "platform_subsidy_rate", "price_elasticity", "category_influence_factor",
)

OPTIONAL_DEFAULTS: dict[str, float] = {
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}

_NON_CATEGORY_SUFFIXES = {"influence_factor", "mix", "composition"}


@dataclass
class BulkImportRecord:
    sourceFile: str
    importedAt: datetime
    status: str
    importedCount: int
    messages: list[str]


def _normalise_header(column: object) -> str:
    return str(column).strip().lower().replace(" ", "_").replace("-", "_")


def _to_number(text: str) -> Optional[float]:
    text = text.strip()
    if text == "":
        return None
    return parse_ratio(text)


def import_projects_from_csv(csv_path: str | Path) -> tuple[list[Project], BulkImportRecord]:
    """Import projects from a CSV file. Rows that fail validation are skipped and reported."""
    path = Path(csv_path)
    messages: list[str] = []
    projects: list[Project] = []

    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    columns = {_normalise_header(c): c for c in df.columns}

    col_map: dict[str, str] = {}
    for field_name, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in columns:
                col_map[field_name] = columns[alias]
                break

    category_cols = [
        (_normalise_header(c)[len("category_"):], columns[_normalise_header(c)])
        for c in df.columns
        if _normalise_header(c).startswith("category_")
        and _normalise_header(c)[len("category_"):] not in _NON_CATEGORY_SUFFIXES
    ]

    missing_cols = [f for f in REQUIRED_IMPORT_FIELDS if f not in col_map]
    if missing_cols:
        messages.append(f"Missing required columns: {', '.join(missing_cols)}")
        record = BulkImportRecord(str(path), datetime.now(), "failed", 0, messages)
        return projects, record

    for row_index, row in df.iterrows():
        if all(str(v).strip() == "" for v in row.values):
            continue
        line_no = int(row_index) + 2  # header is line 1
        try:
            values: dict[str, str] = {f: str(row[col]).strip() for f, col in col_map.items()}
            kwargs: dict[str, object] = {}
            for field_name in ("name", "city", "area", "business_circle_type"):
                if not values.get(field_name, ""):
                    raise ValueError(f"'{field_name}' is empty")
                kwargs[field_name] = values[field_name]
            for field_name in NUMERIC_IMPORT_FIELDS:
                raw = values.get(field_name, "")
                number = _to_number(raw) if raw else None
                if number is None or (isinstance(number, float) and math.isnan(number)):
                    if field_name in REQUIRED_IMPORT_FIELDS:
                        raise ValueError(f"'{field_name}' is empty")
                    number = OPTIONAL_DEFAULTS[field_name]
                kwargs[field_name] = number

            if category_cols:
                categories = {}
                for cat_name, col in category_cols:
                    raw = str(row[col]).strip()
                    if raw:
                        categories[cat_name] = parse_ratio(raw)
            elif "categories" in col_map and str(row[col_map["categories"]]).strip():
                categories = parse_category_text(str(row[col_map["categories"]]))
            else:
                raise ValueError("no category composition found")
            kwargs["categories"] = categories

            project = Project(**kwargs)  # type: ignore[arg-type]
            errors, warnings = project.validate()
            if errors:
                messages.append(f"Line {line_no} rejected: " + "; ".join(errors))
                continue
            for w in warnings:
                messages.append(f"Line {line_no} warning ({project.name}): {w}")
            projects.append(project)
        except (ValueError, TypeError, KeyError) as exc:
            messages.append(f"Line {line_no} rejected: {exc}")

    if not projects:
        status = "failed"
    elif len(projects) < len(df):
        status = "partial"
    else:
        status = "success"
    record = BulkImportRecord(str(path), datetime.now(), status, len(projects), messages)
    return projects, record
