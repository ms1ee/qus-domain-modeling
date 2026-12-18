"""Bulk import of store projects from CSV using src/data/template.csv as the template."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .project_models import Project, parse_category_text, parse_ratio, validate_project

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
)
RATE_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}
REQUIRED_FIELDS = {"avg_item_price", "daily_customers", "conversion_rate"}
TEXT_FIELDS = ("city", "area", "business_circle_type")

DEFAULT_VALUES: dict[str, object] = {
    "city": "",
    "area": "",
    "business_circle_type": "commercial",
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 0.0,
    "daily_customers": 0.0,
    "conversion_rate": 0.0,
    "ingredient_cost_ratio": 0.35,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.06,
    "platform_fee_rate": 0.12,
    "initial_investment": 0.0,
}

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "store_name", "store"),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type", "business_district"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_price", "unit_price", "price"),
    "daily_customers": ("daily_customers", "daily_passenger_flow", "passenger_flow"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labour_cost"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost"),
    "initial_investment": ("initial_investment", "investment"),
}


def _normalise_header(header: object) -> str:
    text = str(header).strip().lower()
    return re.sub(r"[\s\-]+", "_", text)


def _lookup(row: dict[str, str], field: str) -> str | None:
    for alias in FIELD_ALIASES.get(field, (field,)):
        value = row.get(alias)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _parse_categories(row: dict[str, str]) -> dict[str, float]:
    categories: dict[str, float] = {}
    for column, value in row.items():
        if column.startswith("category_") and str(value).strip():
            name = column[len("category_"):].replace("_", " ")
            categories[name] = parse_ratio(value, is_rate=True)
    text = row.get("categories", "")
    if text and text.strip():
        categories.update(parse_category_text(text))
    return categories


def import_projects_from_csv(csv_path: str | Path) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Columns are matched by normalised header names (see FIELD_ALIASES). Category
    proportions come from columns named ``category_<name>`` (e.g. ``category_drinks``)
    or from a ``categories`` column formatted as ``main meals:0.5;drinks:0.3``.

    Returns (projects, messages). Rows with errors are skipped and reported.
    """
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalise_header(column) for column in frame.columns]

    projects: list[Project] = []
    messages: list[str] = []

    for index, raw in enumerate(frame.to_dict(orient="records")):
        line_no = index + 2
        row = {str(key): ("" if value is None else str(value)) for key, value in raw.items()}
        if all(value.strip() == "" for value in row.values()):
            continue
        try:
            values: dict[str, object] = {}
            for field in NUMERIC_FIELDS:
                text = _lookup(row, field)
                if text is None:
                    if field in REQUIRED_FIELDS:
                        raise ValueError(f"missing required value '{field}'")
                    values[field] = DEFAULT_VALUES[field]
                    continue
                if field in RATE_FIELDS:
                    values[field] = parse_ratio(text, is_rate=True)
                else:
                    values[field] = float(text.replace(",", "").rstrip("%"))
            for field in TEXT_FIELDS:
                text = _lookup(row, field)
                values[field] = text if text is not None else DEFAULT_VALUES[field]

            name = _lookup(row, "name") or f"store_{line_no - 1}"
            categories = _parse_categories(row)
            if not categories:
                categories = {"general": 1.0}
                messages.append(f"row {line_no} [{name}] warning: no categories given; using 'general'")

            project = Project(name=name, categories=categories, **values)
            errors, warnings = validate_project(project)
            for warning in warnings:
                messages.append(f"row {line_no} [{name}] warning: {warning}")
            if errors:
                for error in errors:
                    messages.append(f"row {line_no} [{name}] error: {error}")
                messages.append(f"row {line_no} [{name}] skipped")
                continue
            projects.append(project)
        except (ValueError, KeyError) as exc:
            messages.append(f"row {line_no} error: {exc}")
    return projects, messages
