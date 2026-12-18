"""Bulk import of store projects from CSV, using src/data/template.csv as template."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Union

import pandas as pd

from .constants import TEMPLATE_PATH
from .project_models import Project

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
PERCENT_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}

ALIASES = {
    "store_name": "name",
    "project_name": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "business_circle": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "long": "longitude",
    "avg_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "daily_customer": "daily_customers",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
}


def _normalize_column(column: Any) -> str:
    text = re.sub(r"[\s\-]+", "_", str(column).strip().lower())
    return ALIASES.get(text, text)


def _parse_number(text: Any, percent: bool = False) -> float:
    raw = str(text).strip().replace(",", "")
    if raw == "":
        raise ValueError("empty value")
    is_percent_sign = raw.endswith("%")
    value = float(raw.rstrip("%").strip())
    if is_percent_sign or (percent and abs(value) > 1.0):
        value /= 100.0
    return value


def _parse_categories(record: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for column, text in record.items():
        if column.startswith("category_") and str(text).strip():
            name = column[len("category_"):]
            categories[name] = _parse_number(text, percent=True)
    if not categories and record.get("categories", "").strip():
        for part in re.split(r"[;|]", record["categories"]):
            if not part.strip():
                continue
            pieces = re.split(r"[:=]", part, maxsplit=1)
            if len(pieces) != 2:
                raise ValueError(f"invalid category entry '{part}', use name:ratio")
            categories[pieces[0].strip()] = _parse_number(pieces[1], percent=True)
    return categories


def _row_to_project(record: Dict[str, str], line: int) -> Project:
    text_values: Dict[str, str] = {}
    for field_name in TEXT_FIELDS:
        text_values[field_name] = record.get(field_name, "").strip()
    if not text_values["name"]:
        text_values["name"] = f"store_row_{line}"
    for field_name in ("city", "area", "business_circle_type"):
        if not text_values[field_name]:
            raise ValueError(f"'{field_name}' is empty")

    numeric_values: Dict[str, float] = {}
    for field_name in NUMERIC_FIELDS:
        text = record.get(field_name, "")
        if not str(text).strip():
            raise ValueError(f"'{field_name}' is empty")
        numeric_values[field_name] = _parse_number(text, percent=field_name in PERCENT_FIELDS)

    categories = _parse_categories(record)
    if not categories:
        raise ValueError("no category proportions found")

    return Project(categories=categories, **text_values, **numeric_values)


def import_projects_from_csv(csv_path: Union[str, Path] = TEMPLATE_PATH) -> Dict[str, Any]:
    """Import projects from a CSV file.

    Returns a dictionary describing the import job with keys:
    ``status`` ("success", "partial" or "failed"), ``extracted_metrics`` (int),
    ``projects`` (list of Project), ``errors`` (list of str),
    ``source_file_path``, ``template_path`` and ``imported_at``.
    """
    source = Path(csv_path)
    job: Dict[str, Any] = {
        "source_file_path": str(source),
        "template_path": str(TEMPLATE_PATH),
        "imported_at": datetime.now().isoformat(timespec="seconds"),
        "status": "failed",
        "extracted_metrics": 0,
        "projects": [],
        "errors": [],
    }

    try:
        frame = pd.read_csv(source, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    except Exception as exc:  # pandas raises several exception types
        job["errors"].append(f"cannot read CSV file: {exc}")
        return job

    frame.columns = [_normalize_column(column) for column in frame.columns]
    records = frame.to_dict(orient="records")
    if not records:
        job["errors"].append("the CSV file contains no data rows")
        return job

    metrics_per_row = len(TEXT_FIELDS) + len(NUMERIC_FIELDS)
    for index, row in enumerate(records, start=2):
        record = {str(k): ("" if v is None else str(v)) for k, v in row.items()}
        try:
            project = _row_to_project(record, index)
        except (ValueError, TypeError) as exc:
            job["errors"].append(f"row {index}: {exc}")
            continue
        job["projects"].append(project)
        job["extracted_metrics"] += metrics_per_row + len(project.categories)

    if job["projects"] and not job["errors"]:
        job["status"] = "success"
    elif job["projects"]:
        job["status"] = "partial"
    else:
        job["status"] = "failed"
    return job
