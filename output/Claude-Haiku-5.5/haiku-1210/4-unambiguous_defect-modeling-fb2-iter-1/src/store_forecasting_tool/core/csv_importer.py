"""Bulk CSV import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Union

import pandas as pd

from .project_models import Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

FIELD_ALIASES: Dict[str, Sequence[str]] = {
    "name": ("name", "store_name", "project_name", "store", "project"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_district",
        "circle_type",
        "business_type",
    ),
    "longitude": ("longitude", "lon", "lng", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price", "average_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic", "exposure"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity_coefficient": ("price_elasticity_coefficient", "price_elasticity"),
    "category_influence_factor": ("category_influence_factor", "influence_factor"),
}

REQUIRED_FIELDS = (
    "name",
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
    "price_elasticity_coefficient",
    "category_influence_factor",
)

# Columns that start with "category_" but are not category proportions.
RESERVED_CATEGORY_COLUMNS = {"category_influence_factor"}


@dataclass
class DataImport:
    """Result of a bulk import run."""

    source_file_path: str
    imported_at: datetime
    status: str
    projects: List[Project] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


def _normalise_header(column: object) -> str:
    return str(column).strip().lower().replace(" ", "_").replace("-", "_")


def _parse_number(text: str) -> float:
    cleaned = text.strip().replace(",", "")
    if cleaned.endswith("%"):
        return float(cleaned[:-1]) / 100.0
    return float(cleaned)


def _parse_categories(text: str) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for chunk in text.replace(",", ";").split(";"):
        if ":" not in chunk:
            continue
        name, ratio = chunk.split(":", 1)
        if name.strip():
            categories[name.strip()] = _parse_number(ratio)
    return categories


def _row_to_project(row: pd.Series, column_map: Dict[str, str], category_columns: List[str]) -> Project:
    def raw(field_name: str) -> Optional[str]:
        column = column_map.get(field_name)
        if column is None:
            return None
        text = str(row[column]).strip()
        return text if text else None

    values: Dict[str, object] = {}
    name = raw("name")
    if not name:
        raise ValueError("store name is empty")
    values["name"] = name

    for text_field, default in (("city", ""), ("area", ""), ("business_circle_type", "Commercial")):
        values[text_field] = raw(text_field) or default

    for numeric_field in NUMERIC_FIELDS:
        text = raw(numeric_field)
        if text is None:
            if numeric_field in REQUIRED_FIELDS:
                raise ValueError(f"missing value for '{numeric_field}'")
            if numeric_field in ("longitude", "latitude"):
                values[numeric_field] = 0.0
            continue
        try:
            values[numeric_field] = _parse_number(text)
        except ValueError as exc:
            raise ValueError(f"invalid number for '{numeric_field}': {text!r}") from exc

    categories: Dict[str, float] = {}
    for column in category_columns:
        text = str(row[column]).strip()
        if not text:
            continue
        try:
            categories[column[len("category_"):].replace("_", " ").title()] = _parse_number(text)
        except ValueError as exc:
            raise ValueError(f"invalid category proportion in column '{column}'") from exc
    categories_column = column_map.get("categories")
    if not categories and "categories" in row.index:
        categories = _parse_categories(str(row["categories"]))
    if not categories:
        categories = {"General": 1.0}
    total = sum(categories.values())
    if total > 1.5:
        categories = {key: value / 100.0 for key, value in categories.items()}

    project = Project(
        name=values["name"],
        city=values["city"],
        area=values["area"],
        business_circle_type=values["business_circle_type"],
        longitude=values.get("longitude", 0.0),
        latitude=values.get("latitude", 0.0),
        categories=categories,
        avg_item_price=values["avg_item_price"],
        daily_customers=values["daily_customers"],
        conversion_rate=values["conversion_rate"],
        ingredient_cost_ratio=values["ingredient_cost_ratio"],
        packaging_cost_ratio=values["packaging_cost_ratio"],
        monthly_rent=values["monthly_rent"],
        monthly_labor_cost=values["monthly_labor_cost"],
        monthly_marketing_cost=values["monthly_marketing_cost"],
        commission_rate=values["commission_rate"],
        platform_fee_rate=values["platform_fee_rate"],
        initial_investment=values["initial_investment"],
    )
    if "platform_subsidy_rate" in values:
        project.platform_subsidy_rate = float(values["platform_subsidy_rate"])
    if "price_elasticity_coefficient" in values:
        project.price_elasticity_coefficient = float(values["price_elasticity_coefficient"])
    if "category_influence_factor" in values:
        project.category_influence_factor = float(values["category_influence_factor"])
    del categories_column
    return project


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> DataImport:
    """Import store projects from a CSV file.

    Headers are matched case-insensitively against known field aliases. Category
    proportions can be given as ``category_<name>`` columns or as a single
    ``categories`` column formatted as ``name:ratio;name:ratio``.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    result = DataImport(source_file_path=str(path), imported_at=datetime.now(), status="pending")

    if not path.exists():
        result.status = "failed"
        result.errors.append(f"CSV file not found: {path}")
        return result

    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except Exception as exc:  # pandas raises several error types
        result.status = "failed"
        result.errors.append(f"Could not read CSV: {exc}")
        return result

    frame.columns = [_normalise_header(column) for column in frame.columns]
    column_map: Dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in frame.columns:
                column_map[field_name] = alias
                break
    if "categories" in frame.columns:
        column_map["categories"] = "categories"

    missing = [name for name in REQUIRED_FIELDS if name not in column_map]
    if missing:
        result.status = "failed"
        result.errors.append("Missing required columns: " + ", ".join(missing))
        return result

    category_columns = [
        column
        for column in frame.columns
        if column.startswith("category_") and column not in RESERVED_CATEGORY_COLUMNS
    ]

    for row_index, row in frame.iterrows():
        line_number = int(row_index) + 2
        try:
            project = _row_to_project(row, column_map, category_columns)
        except ValueError as exc:
            result.errors.append(f"Row {line_number}: {exc}")
            continue
        result.projects.append(project)

    if result.projects and not result.errors:
        result.status = "completed"
    elif result.projects:
        result.status = "partial"
    else:
        result.status = "failed"
    return result
