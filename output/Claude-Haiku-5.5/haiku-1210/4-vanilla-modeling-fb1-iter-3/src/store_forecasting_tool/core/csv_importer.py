"""Bulk project import from CSV using src/data/template.csv as the template."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Union

import pandas as pd

from .project_models import NUMERIC_FIELDS, TEXT_FIELDS, TEMPLATE_PATH, Project, parse_category_string

ALIASES: Dict[str, Sequence[str]] = {
    "name": ("name", "store_name", "project_name", "store", "project"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": ("business_circle_type", "business_district_type", "business_circle",
                             "district_type", "circle_type"),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "avg_price", "average_price"),
    "daily_customers": ("daily_customers", "daily_passenger_flow", "passenger_flow", "exposure", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "instore_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labour_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment", "capex"),
}
REQUIRED_FIELDS = ("avg_item_price", "daily_customers", "conversion_rate")
RATE_FIELDS = ("ingredient_cost_ratio", "packaging_cost_ratio", "conversion_rate",
               "commission_rate", "platform_fee_rate")
CATEGORY_PREFIXES = ("category_", "cat_")
CATEGORY_LIST_HEADERS = ("categories", "category_mix")


def _normalize_header(header: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _parse_number(raw: object, field: str, row_no: int) -> Optional[float]:
    text = str(raw).strip()
    if text == "":
        return None
    is_percent = text.endswith("%")
    try:
        value = float(text.rstrip("%").replace(",", ""))
    except ValueError as exc:
        raise ValueError(f"Row {row_no}: '{field}' must be numeric, got '{raw}'") from exc
    if is_percent:
        value /= 100.0
    elif field in RATE_FIELDS and 1.0 < value <= 100.0:
        value /= 100.0
    return value


def _map_columns(columns: Sequence[str]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for canonical, aliases in ALIASES.items():
        for alias in aliases:
            if alias in columns:
                mapping[canonical] = alias
                break
    return mapping


def read_template_columns(path: Union[str, Path, None] = None) -> List[str]:
    """Return the column names defined by the import template."""
    frame = pd.read_csv(Path(path or TEMPLATE_PATH), dtype=str, nrows=0, encoding="utf-8-sig")
    return [str(c).strip() for c in frame.columns]


def import_projects_from_csv(csv_path: Union[str, Path, None] = None) -> List[Project]:
    """Import projects from a CSV file. Key metrics are extracted automatically by column alias."""
    path = Path(csv_path or TEMPLATE_PATH)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    original_columns = list(frame.columns)
    frame.columns = [_normalize_header(c) for c in original_columns]
    columns = list(frame.columns)
    column_map = _map_columns(columns)

    projects: List[Project] = []
    for row_index, row in enumerate(frame.to_dict(orient="records")):
        row_no = row_index + 2  # header is line 1
        if all(str(v).strip() == "" for v in row.values()):
            continue

        values: Dict[str, float] = {}
        for field in NUMERIC_FIELDS:
            header = column_map.get(field)
            raw = row.get(header, "") if header else ""
            value = _parse_number(raw, field, row_no)
            if value is None:
                if field in REQUIRED_FIELDS:
                    raise ValueError(f"Row {row_no}: missing required field '{field}'")
                value = 0.0
            values[field] = value

        texts: Dict[str, str] = {}
        for field in TEXT_FIELDS:
            header = column_map.get(field)
            texts[field] = str(row.get(header, "")).strip() if header else ""

        categories: Dict[str, float] = {}
        for header in columns:
            if header in CATEGORY_LIST_HEADERS:
                text = str(row.get(header, "")).strip()
                if text:
                    categories.update(parse_category_string(text))
                continue
            for prefix in CATEGORY_PREFIXES:
                if header.startswith(prefix) and len(header) > len(prefix):
                    value = _parse_number(row.get(header, ""), "category ratio", row_no)
                    if value is not None:
                        if 1.0 < value <= 100.0:
                            value /= 100.0
                        categories[header[len(prefix):]] = value
        if not categories:
            categories = {"General": 1.0}

        name = texts["name"] or f"store_{row_no - 1}"
        projects.append(
            Project(
                name=name,
                city=texts["city"],
                area=texts["area"],
                business_circle_type=texts["business_circle_type"],
                categories=categories,
                **values,
            )
        )
    return projects
