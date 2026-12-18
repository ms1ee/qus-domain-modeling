"""Bulk import of store projects from CSV files.

The template is ``src/data/template.csv``. Column headers are matched
case-insensitively; spaces and hyphens are treated as underscores. Each
row becomes one project. Category proportions are read from columns whose
names start with ``category_`` or ``cat_`` (e.g. ``category_main``) or from a
single ``categories`` column written as ``main:0.5;side:0.3;drink:0.2``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_models import Project


TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

COLUMN_ALIASES: Dict[str, tuple] = {
    "name": ("name", "store_name", "store", "project_name"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "circle_type",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "daily_traffic", "exposure"),
    "conversion_rate": ("conversion_rate", "order_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

CATEGORY_COLUMN_PREFIXES = ("category_", "cat_")


def _normalize_header(header: Any) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _first_value(row: Dict[str, str], aliases: tuple) -> str:
    for alias in aliases:
        value = row.get(alias, "")
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def _parse_float(text: str, default: float) -> float:
    raw = str(text).strip().replace(",", "")
    if raw == "":
        return default
    percent = raw.endswith("%")
    if percent:
        raw = raw[:-1]
    try:
        value = float(raw)
    except ValueError:
        return default
    return value / 100.0 if percent else value


def _parse_categories(row: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for column, value in row.items():
        for prefix in CATEGORY_COLUMN_PREFIXES:
            if column.startswith(prefix) and len(column) > len(prefix):
                ratio = _parse_float(value, 0.0)
                if ratio > 0:
                    categories[column[len(prefix):]] = ratio
                break
    combined = _first_value(row, ("categories",))
    if combined:
        for pair in combined.split(";"):
            if ":" not in pair:
                continue
            key, _, value = pair.partition(":")
            ratio = _parse_float(value, 0.0)
            if key.strip() and ratio > 0:
                categories[key.strip()] = ratio
    total = sum(categories.values())
    if total > 1.5:
        categories = {key: value / 100.0 for key, value in categories.items()}
    return categories


def import_projects_from_csv(file_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Read projects from a CSV file and return them as Project objects."""
    path = Path(file_path) if file_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_header(column) for column in frame.columns]

    projects: List[Project] = []
    for index, row in enumerate(frame.to_dict("records"), start=1):
        row = {str(key): ("" if value is None else str(value)) for key, value in row.items()}
        text = {field: _first_value(row, aliases) for field, aliases in COLUMN_ALIASES.items()}
        if not any(text.values()) and not _parse_categories(row):
            continue

        name = text["name"] or f"imported_store_{index}"
        project = Project(
            name=name,
            city=text["city"],
            area=text["area"],
            business_circle_type=text["business_circle_type"],
            longitude=_parse_float(text["longitude"], 0.0),
            latitude=_parse_float(text["latitude"], 0.0),
            categories=_parse_categories(row),
            avg_item_price=_parse_float(text["avg_item_price"], 0.0),
            daily_customers=_parse_float(text["daily_customers"], 0.0),
            conversion_rate=_parse_float(text["conversion_rate"], 0.0),
            ingredient_cost_ratio=_parse_float(text["ingredient_cost_ratio"], 0.0),
            packaging_cost_ratio=_parse_float(text["packaging_cost_ratio"], 0.0),
            monthly_rent=_parse_float(text["monthly_rent"], 0.0),
            monthly_labor_cost=_parse_float(text["monthly_labor_cost"], 0.0),
            monthly_marketing_cost=_parse_float(text["monthly_marketing_cost"], 0.0),
            commission_rate=_parse_float(text["commission_rate"], 0.0),
            platform_fee_rate=_parse_float(text["platform_fee_rate"], 0.0),
            initial_investment=_parse_float(text["initial_investment"], 0.0),
        )
        projects.append(project)
    return projects
