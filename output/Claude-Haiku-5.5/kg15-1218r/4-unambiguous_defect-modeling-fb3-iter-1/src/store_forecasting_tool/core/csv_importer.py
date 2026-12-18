"""Bulk import of projects from CSV files based on src/data/template.csv."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Tuple, Union

import pandas as pd

from .project_models import Project
from .validation import parse_categories, parse_number, validate_project

# <package root>/src/data/template.csv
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
)
OPTIONAL_FIELDS: Dict[str, float] = {
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}

ALIASES = {
    "store_name": "name",
    "store": "name",
    "region": "area",
    "district_type": "business_circle_type",
    "business_district_type": "business_circle_type",
    "lat": "latitude",
    "lng": "longitude",
    "lon": "longitude",
    "price": "avg_item_price",
    "customers": "daily_customers",
    "daily_traffic": "daily_customers",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
}


def _normalize_header(header: str) -> str:
    key = re.sub(r"[\s\-]+", "_", str(header).strip().lower())
    return ALIASES.get(key, key)


def _cell(row: pd.Series, key: str) -> str:
    value = row.get(key, "")
    if value is None:
        return ""
    return str(value).strip()


def _row_to_project(row: pd.Series, columns: List[str]) -> Project:
    texts: Dict[str, str] = {}
    for field in TEXT_FIELDS:
        text = _cell(row, field)
        if not text:
            raise ValueError(f"'{field}' is empty")
        texts[field] = text

    numbers: Dict[str, float] = {}
    for field in NUMERIC_FIELDS:
        text = _cell(row, field)
        if not text:
            raise ValueError(f"'{field}' is empty")
        try:
            numbers[field] = parse_number(text)
        except ValueError:
            raise ValueError(f"'{field}' is not a number: {text!r}") from None

    categories_text = _cell(row, "categories")
    if categories_text:
        categories = parse_categories(categories_text)
    else:
        categories = {}
        for column in columns:
            if column.startswith("category_") and column not in OPTIONAL_FIELDS:
                value = _cell(row, column)
                if value:
                    categories[column[len("category_"):]] = parse_number(value)
        if not categories:
            raise ValueError("no category structure found")

    project = Project(
        name=texts["name"],
        city=texts["city"],
        area=texts["area"],
        business_circle_type=texts["business_circle_type"],
        longitude=numbers["longitude"],
        latitude=numbers["latitude"],
        categories=categories,
        avg_item_price=numbers["avg_item_price"],
        daily_customers=numbers["daily_customers"],
        conversion_rate=numbers["conversion_rate"],
        ingredient_cost_ratio=numbers["ingredient_cost_ratio"],
        packaging_cost_ratio=numbers["packaging_cost_ratio"],
        monthly_rent=numbers["monthly_rent"],
        monthly_labor_cost=numbers["monthly_labor_cost"],
        monthly_marketing_cost=numbers["monthly_marketing_cost"],
        commission_rate=numbers["commission_rate"],
        platform_fee_rate=numbers["platform_fee_rate"],
        initial_investment=numbers["initial_investment"],
    )
    for field, default in OPTIONAL_FIELDS.items():
        text = _cell(row, field)
        setattr(project, field, parse_number(text) if text else default)
    return project


def import_projects_from_csv(
    csv_path: Union[str, Path] = TEMPLATE_PATH,
) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns (projects, messages). Messages describe skipped rows (errors)
    and validation warnings for imported rows.
    Raises ValueError if required columns are missing.
    """
    frame = pd.read_csv(csv_path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    frame.columns = [_normalize_header(column) for column in frame.columns]
    columns = list(frame.columns)

    required = list(TEXT_FIELDS) + list(NUMERIC_FIELDS)
    missing = [field for field in required if field not in columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    projects: List[Project] = []
    messages: List[str] = []
    for index, row in frame.iterrows():
        line_no = int(index) + 2  # header is line 1
        try:
            project = _row_to_project(row, columns)
        except ValueError as exc:
            messages.append(f"Row {line_no} skipped: {exc}")
            continue
        errors, warnings = validate_project(project)
        if errors:
            messages.extend(f"Row {line_no} skipped: {error}" for error in errors)
            continue
        projects.append(project)
        messages.extend(f"Row {line_no} warning: {warning}" for warning in warnings)
    return projects, messages
