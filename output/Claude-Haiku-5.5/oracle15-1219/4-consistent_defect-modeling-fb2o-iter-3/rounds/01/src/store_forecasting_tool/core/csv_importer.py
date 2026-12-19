"""Bulk import of project data from CSV files using src/data/template.csv as the template."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from .project_models import Project

logger = logging.getLogger(__name__)

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

REQUIRED_FIELDS = ("name", "avg_item_price", "daily_customers", "conversion_rate")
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

_COLUMN_ALIASES: Dict[str, tuple] = {
    "name": ("store_name", "project_name", "store"),
    "city": ("city_name",),
    "area": ("region", "district", "area_name"),
    "business_circle_type": ("business_district_type", "business_district", "business_circle", "circle_type"),
    "longitude": ("lng", "lon", "long"),
    "latitude": ("lat",),
    "categories": ("category_mix", "category_proportions", "category_composition"),
    "avg_item_price": ("unit_price", "average_price", "avg_price", "item_price"),
    "daily_customers": ("daily_passenger_flow", "daily_traffic", "passenger_flow", "exposure_customers"),
    "conversion_rate": ("in_store_conversion_rate", "conversion"),
    "ingredient_cost_ratio": ("ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_ratio", "package_cost_ratio"),
    "monthly_rent": ("rent", "rent_monthly"),
    "monthly_labor_cost": ("labor_cost", "labor", "salary_monthly"),
    "monthly_marketing_cost": ("marketing_cost", "marketing", "promotion_cost"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee", "platform_rate"),
    "initial_investment": ("investment", "capex"),
}


def _normalize_header(header) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _canonical_columns(columns) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for column in columns:
        norm = _normalize_header(column)
        for canonical, aliases in _COLUMN_ALIASES.items():
            if norm == canonical or norm in aliases:
                mapping.setdefault(canonical, column)
    return mapping


def _to_float(text, field: str, required: bool = False) -> float:
    raw = "" if text is None else str(text).strip()
    if raw == "" or raw.lower() in ("nan", "none", "null"):
        if required:
            raise ValueError(f"missing value for '{field}'")
        return 0.0
    is_percent = raw.endswith("%")
    cleaned = raw.rstrip("%").replace(",", "").strip()
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"'{field}' is not a number: {raw!r}") from exc
    return value / 100.0 if is_percent else value


def _parse_category_text(text: str) -> Dict[str, float]:
    """Parse text such as ``A:0.5;B:0.3;C:0.2`` into a dictionary."""
    categories: Dict[str, float] = {}
    for chunk in str(text).split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        if ":" not in chunk:
            raise ValueError(f"invalid category entry {chunk!r}; expected 'name:ratio'")
        name, ratio = chunk.split(":", 1)
        categories[name.strip()] = _to_float(ratio, f"category {name.strip()}")
    return categories


def _row_to_project(row, mapping: Dict[str, str], category_columns: Dict[str, str]) -> Project:
    def get(field: str):
        column = mapping.get(field)
        return "" if column is None else row[column]

    kwargs = {}
    kwargs["name"] = str(get("name")).strip()
    kwargs["city"] = str(get("city")).strip()
    kwargs["area"] = str(get("area")).strip()
    kwargs["business_circle_type"] = str(get("business_circle_type")).strip()
    for field in NUMERIC_FIELDS:
        kwargs[field] = _to_float(get(field), field, required=field in REQUIRED_FIELDS)

    if category_columns:
        categories = {}
        for label, column in category_columns.items():
            ratio = _to_float(row[column], f"category {label}")
            if ratio > 0:
                categories[label] = ratio
    elif mapping.get("categories") is not None and str(get("categories")).strip():
        categories = _parse_category_text(get("categories"))
    else:
        categories = {"General": 1.0}
    kwargs["categories"] = categories

    return Project(**kwargs)


def import_projects_from_csv(file_path: Optional[str] = None) -> List[Project]:
    """Import projects from a CSV file.

    Key metrics are extracted automatically from the columns. Rows that fail
    validation are skipped and logged as warnings.
    """
    path = Path(file_path) if file_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    mapping = _canonical_columns(frame.columns)
    missing = [field for field in REQUIRED_FIELDS if field not in mapping]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    mapped_columns = set(mapping.values())
    category_columns: Dict[str, str] = {}
    for column in frame.columns:
        if column in mapped_columns:
            continue
        norm = _normalize_header(column)
        if norm.startswith("category_") and len(norm) > len("category_"):
            label = str(column).strip()[len("category_"):].strip() or norm[len("category_"):]
            category_columns[label] = column

    projects: List[Project] = []
    for index, row in frame.iterrows():
        try:
            projects.append(_row_to_project(row, mapping, category_columns))
        except (ValueError, KeyError) as exc:
            logger.warning("CSV row %d skipped: %s", index + 2, exc)
    return projects
