"""Bulk import of store projects from CSV files.

The column layout follows src/data/template.csv. Column names are matched
case-insensitively; spaces and hyphens are normalised to underscores. Category
proportions may be given either as ``category_<name>`` columns or as a single
``categories`` column such as ``rice:0.4;noodles:0.3;drinks:0.3``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .project_models import Project, parse_category_text

FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("name", "store_name", "store", "project_name", "project", "store_id"),
    "city": ("city",),
    "area": ("area", "region", "district_region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "circle_type",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price", "avg_unit_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_exposure", "daily_traffic", "exposure"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "instore_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "ingredient_cost"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio", "packaging_cost"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor", "salary_cost"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee", "delivery_fee_rate"),
    "initial_investment": ("initial_investment", "investment", "capex"),
}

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
RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
TEXT_DEFAULTS = {"city": "Unknown", "area": "Unknown", "business_circle_type": "mixed"}


def _normalize_header(header: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _read_csv(path: Path) -> pd.DataFrame:
    df = None
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
    if df is None:
        raise ValueError(f"Could not decode CSV file: {path}")
    df.columns = [_normalize_header(c) for c in df.columns]
    return df


def _build_column_map(columns: List[str]) -> Dict[str, str]:
    available = set(columns)
    mapping: Dict[str, str] = {}
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in available:
                mapping[field] = alias
                break
    return mapping


def _to_float(text: Any) -> Optional[float]:
    if text is None:
        return None
    cleaned = str(text).strip().replace("%", "").replace(",", "")
    if cleaned == "" or cleaned.lower() in {"nan", "none", "null", "-"}:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _cell(row: Dict[str, Any], colmap: Dict[str, str], field: str) -> Any:
    column = colmap.get(field)
    if column is None:
        return ""
    return row.get(column, "")


def _row_to_project(
    row: Dict[str, Any],
    index: int,
    colmap: Dict[str, str],
    source: str,
    messages: List[str],
) -> Project:
    name = str(_cell(row, colmap, "name")).strip() or f"Store_{index}"
    if "name" not in colmap:
        name = f"Store_{index}"

    text_values: Dict[str, str] = {}
    for field in TEXT_FIELDS:
        if field == "name":
            continue
        value = str(_cell(row, colmap, field)).strip()
        if not value:
            value = TEXT_DEFAULTS[field]
            messages.append(f"Row {index}: '{field}' missing, default '{value}' used")
        text_values[field] = value

    numbers: Dict[str, float] = {}
    for field in NUMERIC_FIELDS:
        value = _to_float(_cell(row, colmap, field))
        if value is None:
            messages.append(f"Row {index}: '{field}' missing, default 0 used")
            value = 0.0
        if field in RATE_FIELDS and value > 1:
            value = value / 100.0
        numbers[field] = value

    categories: Dict[str, float] = {}
    for column, cell in row.items():
        column_name = str(column)
        if column_name.startswith("category_"):
            value = _to_float(cell)
            if value is not None and value > 0:
                category = column_name[len("category_"):]
                categories[category] = value / 100.0 if value > 1 else value
    if "categories" in row and str(row["categories"]).strip():
        try:
            categories.update(parse_category_text(str(row["categories"])))
        except ValueError as exc:
            messages.append(f"Row {index}: {exc}")

    total = sum(categories.values())
    if total > 0 and abs(total - 1.0) > 0.01:
        categories = {k: v / total for k, v in categories.items()}
        messages.append(f"Row {index}: category proportions normalised to sum to 1.0")

    project = Project(
        name=name,
        city=text_values["city"],
        area=text_values["area"],
        business_circle_type=text_values["business_circle_type"],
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
    project.source_file = source
    messages.append(
        f"Row {index} '{name}': avg price {project.avg_item_price:.2f}, "
        f"daily customers {project.daily_customers:.0f}, "
        f"conversion {project.conversion_rate:.1%}, "
        f"ingredient ratio {project.ingredient_cost_ratio:.1%}, "
        f"rent {project.monthly_rent:.0f}/month"
    )
    return project


def import_projects_from_csv(file_path) -> Tuple[List[Project], List[str]]:
    """Import store projects from a CSV file.

    Returns a tuple ``(projects, messages)`` where messages contain the import
    summary, extracted key metrics per store and any data warnings.
    """
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")
    df = _read_csv(path)
    colmap = _build_column_map(list(df.columns))
    messages: List[str] = []
    if "name" not in colmap:
        messages.append("No store name column found; names were generated automatically.")

    projects: List[Project] = []
    for index, row in enumerate(df.to_dict("records"), start=1):
        if all(str(value).strip() == "" for value in row.values()):
            continue
        projects.append(_row_to_project(row, index, colmap, str(path), messages))

    if not projects:
        raise ValueError("No store rows were found in the CSV file")
    messages.insert(0, f"Imported {len(projects)} store(s) from {path.name}")
    return projects, messages
