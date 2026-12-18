"""Bulk CSV import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd

from .project_models import Project
from .validation import RATIO_FIELDS, validate_project

FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("name", "project_name", "projectname", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": (
        "business_circle_type", "business_district_type", "circle_type", "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "exposure", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

NUMERIC_FIELDS = (
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
)


@dataclass
class ImportJob:
    """Record of one CSV import."""

    csv_file_path: str
    imported_record_count: int
    imported_at: datetime
    errors: List[str] = field(default_factory=list)


def _clean(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text = str(value).strip()
    if text == "" or text.lower() == "nan":
        return None
    return text


def _to_float(raw: Any, is_ratio: bool = False) -> Optional[float]:
    text = _clean(raw)
    if text is None:
        return None
    is_percent = text.endswith("%")
    try:
        value = float(text.rstrip("%").strip())
    except ValueError:
        return None
    if is_percent:
        value /= 100.0
    elif is_ratio and value > 1.0:
        value /= 100.0  # e.g. "35" meaning 35%
    return value


def _pick(row: Dict[str, Any], field_name: str) -> Optional[str]:
    for alias in FIELD_ALIASES[field_name]:
        if alias in row:
            cleaned = _clean(row[alias])
            if cleaned is not None:
                return cleaned
    return None


def _parse_category_text(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in re.split(r"[;,|]", text):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, value = part.split(":", 1)
        elif "=" in part:
            name, value = part.split("=", 1)
        else:
            continue
        ratio = _to_float(value, is_ratio=True)
        if ratio is not None and name.strip():
            result[name.strip()] = ratio
    return result


import re  # placed after helper definitions for readability


def _extract_categories(row: Dict[str, Any]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for key, raw in row.items():
        if key in ("categories", "category_proportions"):
            text = _clean(raw)
            if text:
                categories.update(_parse_category_text(text))
        elif key.startswith("category_") and len(key) > len("category_"):
            ratio = _to_float(raw, is_ratio=True)
            if ratio is not None:
                categories[key[len("category_"):]] = ratio
    return categories


def _row_to_project(row: Dict[str, Any]) -> Project:
    name = _pick(row, "name")
    if not name:
        raise ValueError("missing project name")
    kwargs: Dict[str, Any] = {
        "name": name,
        "city": _pick(row, "city") or "",
        "area": _pick(row, "area") or "",
        "business_circle_type": _pick(row, "business_circle_type") or "",
    }
    for field_name in NUMERIC_FIELDS:
        value = _to_float(_pick(row, field_name), is_ratio=field_name in RATIO_FIELDS)
        if value is None:
            raise ValueError(f"missing or invalid value for '{field_name}'")
        kwargs[field_name] = value
    categories = _extract_categories(row)
    if not categories:
        raise ValueError("no category proportions found")
    kwargs["categories"] = categories
    return Project(**kwargs)


def import_projects_from_csv(csv_path: Union[str, Path]) -> Tuple[List[Project], ImportJob]:
    """Import projects from a CSV file.

    Columns are matched case-insensitively against the template column names
    (aliases are accepted). Categories can be given as a ``categories`` column
    such as ``Rice:0.5;Noodles:0.3;Drinks:0.2`` or as ``category_<name>`` columns.
    Rows that fail parsing or validation are skipped and reported in ``job.errors``.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    frame.columns = [str(c).strip().lower().replace(" ", "_") for c in frame.columns]

    projects: List[Project] = []
    errors: List[str] = []
    for index, record in enumerate(frame.to_dict(orient="records"), start=2):
        try:
            project = _row_to_project(record)
        except (ValueError, KeyError) as exc:
            errors.append(f"Row {index}: {exc}")
            continue
        row_errors, _ = validate_project(project)
        if row_errors:
            errors.append(f"Row {index}: " + "; ".join(row_errors))
            continue
        projects.append(project)

    job = ImportJob(
        csv_file_path=str(path.resolve()),
        imported_record_count=len(projects),
        imported_at=datetime.now(),
        errors=errors,
    )
    return projects, job
