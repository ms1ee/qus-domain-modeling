"""Bulk CSV import of store projects.

The import template is ``src/data/template.csv``. Column headers are matched
case-insensitively; spaces and hyphens are treated as underscores. Category
proportions may be given either as columns named ``category_<name>`` or as a
single ``categories`` column such as ``drink:0.3;main:0.7``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional, Union

import pandas as pd

from .project_models import Project, DATA_DIR
from .validation import validate_project

TEMPLATE_PATH = DATA_DIR / "template.csv"

HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "store_name", "store", "project_name"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": ("business_circle_type", "business_district_type",
                             "circle_type", "district_type"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "item_price"),
    "daily_customers": ("daily_customers", "daily_passenger_flow", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "order_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

RATIO_FIELDS = {
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate",
}


def _normalize_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _cell(row: pd.Series, field_cols: dict[str, str], field: str) -> str:
    column = field_cols.get(field)
    if column is None:
        raise ValueError(f"required column for '{field}' not found")
    return str(row[column]).strip()


def _number(text: str, field: str, ratio: bool = False) -> float:
    if text == "":
        raise ValueError(f"'{field}' is empty")
    is_percent = text.endswith("%")
    cleaned = text.rstrip("%").replace(",", "").strip()
    try:
        value = float(cleaned)
    except ValueError:
        raise ValueError(f"'{field}' is not a number: {text!r}")
    if is_percent:
        value /= 100.0
    elif ratio and value > 1:
        value /= 100.0
    return value


def _parse_categories(row: pd.Series, category_cols: dict[str, str],
                      categories_col: Optional[str]) -> dict[str, float]:
    categories: dict[str, float] = {}
    for name, column in category_cols.items():
        text = str(row[column]).strip()
        if text:
            categories[name] = _number(text, f"category_{name}", ratio=True)
    if categories_col is not None:
        text = str(row[categories_col]).strip()
        for part in filter(None, (p.strip() for p in re.split(r"[;|]", text))):
            if ":" in part:
                key, value = part.split(":", 1)
            elif "=" in part:
                key, value = part.split("=", 1)
            else:
                raise ValueError(f"invalid category entry {part!r}")
            categories[key.strip()] = _number(value.strip(), f"category {key.strip()}", ratio=True)
    if not categories:
        raise ValueError("no category proportions found")
    return categories


def _row_to_project(row: pd.Series, field_cols: dict[str, str],
                    category_cols: dict[str, str],
                    categories_col: Optional[str]) -> Project:
    name = _cell(row, field_cols, "name")
    if not name:
        raise ValueError("project name is empty")
    values: dict[str, float] = {}
    for field in ("longitude", "latitude", "avg_item_price", "daily_customers",
                  "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
                  "monthly_rent", "monthly_labor_cost", "monthly_marketing_cost",
                  "commission_rate", "platform_fee_rate", "initial_investment"):
        values[field] = _number(_cell(row, field_cols, field), field,
                                ratio=field in RATIO_FIELDS)
    return Project(
        name=name,
        city=_cell(row, field_cols, "city"),
        area=_cell(row, field_cols, "area"),
        business_circle_type=_cell(row, field_cols, "business_circle_type"),
        categories=_parse_categories(row, category_cols, categories_col),
        **values,
    )


def import_projects_from_csv(csv_path: Union[str, Path] = TEMPLATE_PATH
                             ) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Returns ``(projects, errors)``: the valid projects and one message per
    rejected row. Key metrics are extracted automatically from the columns.
    """
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    headers = {_normalize_header(col): col for col in df.columns}

    field_cols: dict[str, str] = {}
    for field, aliases in HEADER_ALIASES.items():
        for alias in aliases:
            if alias in headers:
                field_cols[field] = headers[alias]
                break

    category_cols: dict[str, str] = {}
    for norm, original in headers.items():
        if norm.startswith("category_"):
            category_cols[norm[len("category_"):]] = original
    categories_col = headers.get("categories")

    projects: list[Project] = []
    errors: list[str] = []
    for index, row in df.iterrows():
        line_no = int(index) + 2
        try:
            project = _row_to_project(row, field_cols, category_cols, categories_col)
        except ValueError as exc:
            errors.append(f"Row {line_no}: {exc}")
            continue
        report = validate_project(project)
        if report["errors"]:
            errors.append(f"Row {line_no}: " + "; ".join(report["errors"]))
            continue
        projects.append(project)
    return projects, errors
