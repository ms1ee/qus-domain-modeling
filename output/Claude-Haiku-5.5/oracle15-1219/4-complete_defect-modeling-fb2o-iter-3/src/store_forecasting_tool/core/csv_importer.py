"""Bulk import of projects from CSV files using src/data/template.csv as the template."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Union

import pandas as pd

from .project_models import SRC_DIR, Project

TEMPLATE_PATH = SRC_DIR / "data" / "template.csv"

FIELD_ALIASES = {
    "name": ("name", "project_name", "store_name", "store", "store_id", "storeid"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_district",
        "circle_type",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price", "price"),
    "daily_customers": ("daily_customers", "daily_passengers", "daily_traffic", "daily_customer_flow"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_rate"),
    "initial_investment": ("initial_investment", "investment"),
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

REQUIRED_FIELDS = (
    "name",
    "city",
    "area",
    "business_circle_type",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
)

OPTIONAL_DEFAULTS = {
    "longitude": 0.0,
    "latitude": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.10,
    "platform_fee_rate": 0.06,
    "initial_investment": 0.0,
}

RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


def _normalize_header(header: str) -> str:
    text = str(header).strip().lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _parse_number(raw: str) -> float:
    text = raw.strip().replace(",", "")
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    value = float(text)
    if is_percent:
        value /= 100.0
    return value


def import_projects_from_csv(csv_path: Union[str, Path, None] = None) -> List[Project]:
    """Import one project per data row. Key metrics are extracted from matching columns.

    Category proportions are read from columns named ``category_<name>``.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    normalized = {_normalize_header(col): col for col in frame.columns}

    header_map: Dict[str, str] = {}
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                header_map[field] = normalized[alias]
                break

    missing = [field for field in REQUIRED_FIELDS if field not in header_map]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    category_columns: Dict[str, str] = {}
    for col in frame.columns:
        match = re.match(r"^\s*category\s*[_:\-]\s*(.+?)\s*$", str(col), re.IGNORECASE)
        if match:
            category_columns[match.group(1)] = col

    projects: List[Project] = []
    for index, row in frame.iterrows():
        if all(str(value).strip() == "" for value in row.values):
            continue
        row_no = index + 2  # header is line 1

        def cell(field: str) -> str:
            column: Optional[str] = header_map.get(field)
            return str(row[column]).strip() if column is not None else ""

        def number(field: str) -> float:
            raw = cell(field)
            if raw == "":
                if field in OPTIONAL_DEFAULTS:
                    return OPTIONAL_DEFAULTS[field]
                raise ValueError(f"Row {row_no}: '{field}' is empty.")
            try:
                value = _parse_number(raw)
            except ValueError as exc:
                raise ValueError(f"Row {row_no}: '{field}' is not numeric ({raw!r}).") from exc
            if field in RATE_FIELDS and value > 1.0:
                value /= 100.0
            return value

        text_values = {field: cell(field) for field in TEXT_FIELDS}
        if not text_values["name"]:
            text_values["name"] = f"Store_{row_no - 1}"
        for field in ("city", "area", "business_circle_type"):
            if not text_values[field]:
                raise ValueError(f"Row {row_no}: '{field}' is empty.")

        categories: Dict[str, float] = {}
        for cat_name, col in category_columns.items():
            raw = str(row[col]).strip()
            if raw == "":
                continue
            value = _parse_number(raw)
            if value > 1.0:
                value /= 100.0
            categories[cat_name] = value

        project = Project(
            name=text_values["name"],
            city=text_values["city"],
            area=text_values["area"],
            business_circle_type=text_values["business_circle_type"].lower(),
            longitude=number("longitude"),
            latitude=number("latitude"),
            categories=categories,
            avg_item_price=number("avg_item_price"),
            daily_customers=number("daily_customers"),
            conversion_rate=number("conversion_rate"),
            ingredient_cost_ratio=number("ingredient_cost_ratio"),
            packaging_cost_ratio=number("packaging_cost_ratio"),
            monthly_rent=number("monthly_rent"),
            monthly_labor_cost=number("monthly_labor_cost"),
            monthly_marketing_cost=number("monthly_marketing_cost"),
            commission_rate=number("commission_rate"),
            platform_fee_rate=number("platform_fee_rate"),
            initial_investment=number("initial_investment"),
        )
        projects.append(project)
    return projects
