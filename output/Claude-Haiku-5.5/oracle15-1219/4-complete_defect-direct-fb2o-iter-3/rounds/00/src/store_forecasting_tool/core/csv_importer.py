"""Bulk CSV import of projects using src/data/template.csv as the reference layout.

Column names are matched case-insensitively and several common aliases are
accepted. Category mixes may be given either as ``category_<name>`` columns
(e.g. ``category_main``) or as a single ``categories`` column such as
``main:0.6;drink:0.4``. Percentages (e.g. ``30%``) are converted to ratios.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from .project_models import Project, parse_category_text, parse_user_number
from .validators import validate_project

FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "store_name", "project_name", "store"],
    "city": ["city"],
    "area": ["area", "region", "district"],
    "business_circle_type": ["business_circle_type", "business_district_type", "circle_type", "business_type"],
    "longitude": ["longitude", "lng", "lon"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_price", "avg_price", "unit_price"],
    "daily_customers": ["daily_customers", "daily_traffic", "customers_per_day", "daily_exposure"],
    "conversion_rate": ["conversion_rate", "order_conversion_rate", "order_conversion"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "ingredient_cost"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio", "packaging_cost"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "marketing"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment"],
}

TEXT_FIELDS = {"name", "city", "area", "business_circle_type"}
RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}
OPTIONAL_DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
}


def _normalize_header(column: object) -> str:
    return re.sub(r"[\s\-]+", "_", str(column).strip().lower())


def _parse_number(raw: object) -> Optional[float]:
    text = str(raw).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return None
    return parse_user_number(text)


def _parse_categories(row: pd.Series, columns: List[str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for column in columns:
        if column.startswith("category_"):
            name = column[len("category_"):]
            value = _parse_number(row[column])
            if value is None:
                continue
            if value > 1.0:
                value = value / 100.0
            categories[name] = value
    if "categories" in columns:
        text = str(row["categories"]).strip()
        if text:
            if text.startswith("{"):
                parsed = json.loads(text)
                categories.update({str(k): float(v) for k, v in parsed.items()})
            else:
                categories.update(parse_category_text(text))
    return categories


def import_projects_from_csv(csv_path: Path | str) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns (projects, messages). Messages describe skipped rows, validation
    errors and consistency warnings for accepted rows.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_header(column) for column in frame.columns]
    columns = list(frame.columns)

    mapping: Dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in columns:
                mapping[field_name] = alias
                break

    required = [f for f in FIELD_ALIASES if f != "name" and f not in OPTIONAL_DEFAULTS]
    projects: List[Project] = []
    messages: List[str] = []

    for index, row in frame.iterrows():
        row_no = int(index) + 2  # header is line 1
        values: Dict[str, object] = {}
        row_errors: List[str] = []

        for field_name in FIELD_ALIASES:
            column = mapping.get(field_name)
            raw = row[column] if column else ""
            if field_name in TEXT_FIELDS:
                values[field_name] = str(raw).strip()
                continue
            try:
                value = _parse_number(raw)
            except ValueError:
                row_errors.append(f"{field_name}: invalid number '{raw}'")
                continue
            if value is not None and field_name in RATIO_FIELDS and 1.0 < value <= 100.0:
                value = value / 100.0
            values[field_name] = value

        for field_name in required:
            if values.get(field_name) in (None, ""):
                row_errors.append(f"missing {field_name}")
        for field_name, default in OPTIONAL_DEFAULTS.items():
            if values.get(field_name) is None:
                values[field_name] = default

        categories = _parse_categories(row, columns)
        if not categories:
            row_errors.append("no category mix found")

        if row_errors:
            messages.append(f"row {row_no} skipped: " + "; ".join(row_errors))
            continue

        name = str(values.get("name") or "").strip() or f"store_{row_no}"
        project = Project(
            name=name,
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

        errors, warnings = validate_project(project)
        if errors:
            messages.append(f"row {row_no} rejected: " + "; ".join(errors))
            continue
        messages.extend(f"row {row_no} warning: {warning}" for warning in warnings)
        projects.append(project)

    return projects, messages
