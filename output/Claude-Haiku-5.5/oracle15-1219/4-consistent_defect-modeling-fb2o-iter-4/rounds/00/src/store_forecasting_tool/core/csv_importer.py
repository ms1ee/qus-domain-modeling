"""Bulk CSV import of store projects.

The template ``src/data/template.csv`` defines the expected column names.
Headers are normalised (lower case, spaces/hyphens become underscores) and
common aliases are mapped to canonical parameter names. Category proportions
are read either from a JSON object in a ``categories`` column or from
``category_<name>`` columns. Ratio values given as percentages (e.g. ``32``)
are converted to fractions (``0.32``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd

from .project_models import PARAMETER_FIELDS, SRC_DIR, Project

TEMPLATE_PATH: Path = SRC_DIR / "data" / "template.csv"

REQUIRED_FIELDS: Tuple[str, ...] = (
    "name",
    "city",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "initial_investment",
)

OPTIONAL_DEFAULTS: Dict[str, Any] = {
    "area": "",
    "business_circle_type": "",
    "longitude": 0.0,
    "latitude": 0.0,
    "platform_fee_rate": 0.0,
}

RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}
TEXT_FIELDS = {"name", "city", "area", "business_circle_type"}

HEADER_ALIASES: Dict[str, str] = {
    "store_name": "name",
    "store": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "circle_type": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "long": "longitude",
    "avg_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_customer_count": "daily_customers",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labour_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
}


@dataclass
class CSVImportRecord:
    """Metadata describing one CSV import (the CSVImport concept)."""

    file_path: str
    template_path: str
    imported_record_count: int
    imported_at: datetime


def _normalise_header(header: Any) -> str:
    key = str(header).strip().lower().replace(" ", "_").replace("-", "_")
    return HEADER_ALIASES.get(key, key)


def _parse_number(raw: Any, field_name: str, row_no: int) -> float:
    text = str(raw).strip().replace(",", "")
    try:
        if text.endswith("%"):
            return float(text[:-1]) / 100.0
        return float(text)
    except ValueError as exc:
        raise ValueError(
            f"Row {row_no}: '{field_name}' must be numeric, got '{raw}'."
        ) from exc


def _to_ratio(value: float) -> float:
    return value / 100.0 if value > 1.0 else value


def _parse_categories(row: Dict[str, Any], row_no: int) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    raw_json = str(row.get("categories", "")).strip()
    if raw_json:
        try:
            parsed = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Row {row_no}: 'categories' must be a JSON object ({exc})."
            ) from exc
        if not isinstance(parsed, dict):
            raise ValueError(f"Row {row_no}: 'categories' must be a JSON object.")
        for key, value in parsed.items():
            categories[str(key)] = _to_ratio(float(value))
    for column, raw in row.items():
        if str(column).startswith("category_") and str(raw).strip():
            label = str(column)[len("category_"):].replace("_", " ").strip().title()
            categories[label] = _to_ratio(_parse_number(raw, str(column), row_no))
    if not categories:
        categories = {"General": 1.0}
    return categories


def _row_to_project(row: Dict[str, Any], row_no: int) -> Project:
    values: Dict[str, Any] = {}
    for field_name in PARAMETER_FIELDS:
        if field_name == "categories":
            continue
        raw = str(row.get(field_name, "")).strip()
        if field_name in TEXT_FIELDS:
            if raw == "" and field_name in REQUIRED_FIELDS:
                raise ValueError(f"Row {row_no}: required field '{field_name}' is empty.")
            values[field_name] = raw or OPTIONAL_DEFAULTS.get(field_name, "")
            continue
        if raw == "":
            if field_name in REQUIRED_FIELDS:
                raise ValueError(f"Row {row_no}: required field '{field_name}' is empty.")
            values[field_name] = OPTIONAL_DEFAULTS[field_name]
            continue
        number = _parse_number(raw, field_name, row_no)
        if field_name in RATIO_FIELDS:
            number = _to_ratio(number)
        values[field_name] = number
    values["categories"] = _parse_categories(row, row_no)
    return Project(**values)


def import_projects_from_csv(
    file_path: "Path | str",
    template_path: "Path | str" = TEMPLATE_PATH,
) -> Tuple[List[Project], CSVImportRecord]:
    """Import projects from a CSV file.

    Returns:
        (projects, record) where record describes the import.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalise_header(column) for column in frame.columns]
    missing = [field_name for field_name in REQUIRED_FIELDS if field_name not in frame.columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    projects: List[Project] = []
    for row_no, row in enumerate(frame.to_dict(orient="records"), start=2):
        projects.append(_row_to_project(row, row_no))

    record = CSVImportRecord(
        file_path=str(path),
        template_path=str(template_path),
        imported_record_count=len(projects),
        imported_at=datetime.now(),
    )
    return projects, record
