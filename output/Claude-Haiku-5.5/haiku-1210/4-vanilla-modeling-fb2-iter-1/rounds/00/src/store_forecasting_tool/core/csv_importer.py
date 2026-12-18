"""Bulk CSV import using src/data/template.csv as the template."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from ..analysis.cost_analyzer import analyze_costs_and_profits
from ..analysis.prediction_engine import predict_daily_orders
from .project_models import CONSTRUCTOR_FIELDS, TEXT_FIELDS, NUMERIC_FIELDS, TEMPLATE_CSV_PATH, Project

RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}
CATEGORY_PREFIX = "category_"

COLUMN_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("store_name", "project_name", "store"),
    "area": ("region", "district"),
    "business_circle_type": ("business_district_type", "business_district", "circle_type"),
    "longitude": ("lng", "lon"),
    "avg_item_price": ("average_item_price", "customer_unit_price", "unit_price"),
    "daily_customers": ("daily_customer_flow", "daily_traffic"),
    "conversion_rate": ("order_conversion_rate",),
    "ingredient_cost_ratio": ("ingredient_ratio",),
    "packaging_cost_ratio": ("packaging_ratio",),
    "monthly_rent": ("rent",),
    "monthly_labor_cost": ("labor_cost", "labour_cost", "labor"),
    "monthly_marketing_cost": ("marketing_cost", "promotion_cost"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee",),
    "initial_investment": ("investment",),
}


def normalise_header(text: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(text).strip().lower())


def parse_number(text, field: str, ratio: bool = False) -> float:
    """Parse a number. Percent strings ('35%') and values >1 for ratio fields are converted."""
    raw = str(text).strip().replace(",", "")
    if raw == "":
        raise ValueError(f"{field} is empty")
    is_percent = raw.endswith("%")
    if is_percent:
        raw = raw[:-1].strip()
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{field} is not a number: {text!r}") from exc
    if is_percent:
        value /= 100.0
    elif ratio and value > 1.0:
        value /= 100.0
    return value


def _parse_categories_text(text: str) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for part in re.split(r"[;|]", text):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, value = part.rsplit(":", 1)
        elif "=" in part:
            name, value = part.rsplit("=", 1)
        else:
            raise ValueError(f"Category entry must look like 'name:ratio': {part!r}")
        categories[name.strip()] = parse_number(value, f"Category '{name.strip()}'", ratio=True)
    return categories


def _find_column(header_map: Dict[str, str], field: str) -> Optional[str]:
    for candidate in (field,) + COLUMN_ALIASES.get(field, ()):
        if candidate in header_map:
            return header_map[candidate]
    return None


def import_projects_from_csv(path: Union[str, Path] = TEMPLATE_CSV_PATH) -> Tuple[List[Project], List[str]]:
    """Import projects. Returns (projects, row_error_messages)."""
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    header_map = {normalise_header(col): col for col in frame.columns}

    columns = {field: _find_column(header_map, field) for field in CONSTRUCTOR_FIELDS if field != "categories"}
    missing = [field for field, col in columns.items() if col is None and field != "name"]
    if missing:
        raise ValueError("CSV is missing required columns: " + ", ".join(missing))

    category_columns = []
    for norm, original in header_map.items():
        if norm.startswith(CATEGORY_PREFIX):
            label = str(original).strip()[len(CATEGORY_PREFIX):].strip()
            category_columns.append((label, original))
    categories_column = header_map.get("categories")

    projects: List[Project] = []
    errors: List[str] = []
    for index, row in frame.iterrows():
        row_no = index + 2  # header is line 1
        try:
            kwargs = {}
            for field in TEXT_FIELDS:
                col = columns.get(field)
                if col is None:
                    kwargs[field] = f"Store_{row_no}" if field == "name" else ""
                else:
                    kwargs[field] = str(row[col]).strip()
            if not kwargs["name"]:
                kwargs["name"] = f"Store_{row_no}"
            for field in NUMERIC_FIELDS:
                col = columns[field]
                kwargs[field] = parse_number(row[col], field, ratio=field in RATIO_FIELDS)

            categories: Dict[str, float] = {}
            for label, col in category_columns:
                text = str(row[col]).strip()
                if text:
                    categories[label] = parse_number(text, f"Category '{label}'", ratio=True)
            if not categories and categories_column is not None:
                text = str(row[categories_column]).strip()
                if text:
                    categories = _parse_categories_text(text)
            if not categories:
                raise ValueError("no category proportions found")

            projects.append(Project(categories=categories, **kwargs))
        except (ValueError, KeyError) as exc:
            errors.append(f"Row {row_no}: {exc}")
    return projects, errors


def extract_key_metrics(project: Project) -> dict:
    """Extract the key performance metrics for an imported project."""
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    return {
        "average_daily_orders": analysis["predicted_daily_orders"],
        "customer_unit_price": analysis["avg_item_price"],
        "gross_profit_margin": analysis["gross_profit_margin"],
        "net_profit": analysis["net_profit"],
        "payback_period_months": analysis["payback_period_months"],
    }
