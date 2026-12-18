"""Bulk import of store projects from CSV (template: src/data/template.csv)."""

from __future__ import annotations

import json
import math
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .project_models import EXTRA_DEFAULTS, Project

COLUMN_ALIASES = {
    "name": "name",
    "project_name": "name",
    "store_name": "name",
    "city": "city",
    "region": "area",
    "area": "area",
    "business_district_type": "business_circle_type",
    "business_circle_type": "business_circle_type",
    "business_district": "business_circle_type",
    "longitude": "longitude",
    "lng": "longitude",
    "lon": "longitude",
    "latitude": "latitude",
    "lat": "latitude",
    "categories": "categories",
    "avg_item_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "customer_unit_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "daily_customers": "daily_customers",
    "daily_exposure": "daily_customers",
    "conversion_rate": "conversion_rate",
    "in_store_conversion_rate": "conversion_rate",
    "ingredient_cost_ratio": "ingredient_cost_ratio",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_cost_ratio": "packaging_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "monthly_rent": "monthly_rent",
    "rent": "monthly_rent",
    "monthly_labor_cost": "monthly_labor_cost",
    "labor_cost": "monthly_labor_cost",
    "monthly_marketing_cost": "monthly_marketing_cost",
    "marketing_cost": "monthly_marketing_cost",
    "promotion_cost": "monthly_marketing_cost",
    "commission_rate": "commission_rate",
    "platform_fee_rate": "platform_fee_rate",
    "delivery_platform_fee_rate": "platform_fee_rate",
    "initial_investment": "initial_investment",
    "investment": "initial_investment",
    "platform_subsidy_rate": "platform_subsidy_rate",
    "price_elasticity": "price_elasticity",
    "category_influence_factor": "category_influence_factor",
}

_NUMERIC_FIELDS = (
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent",
    "monthly_labor_cost", "monthly_marketing_cost", "commission_rate",
    "platform_fee_rate", "initial_investment",
)
_CATEGORY_HEADER = re.compile(r"^\s*category\s*[_\-.:]\s*(.+?)\s*$", re.IGNORECASE)


def _normalize_header(key: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(key).strip().lstrip("\ufeff").lower())


def _parse_number(text: Any, label: str) -> Optional[float]:
    raw = "" if text is None else str(text).strip().replace(",", "")
    if raw == "":
        return None
    is_percent = raw.endswith("%")
    if is_percent:
        raw = raw[:-1].strip()
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{label} is not a number: {text!r}") from exc
    if not math.isfinite(value):
        raise ValueError(f"{label} is not a finite number: {text!r}")
    return value / 100.0 if is_percent else value


def _parse_ratio(text: Any, label: str) -> float:
    value = _parse_number(text, label)
    if value is None:
        raise ValueError(f"{label} has no value")
    if value > 1.0:  # e.g. "45" meaning 45%
        value = value / 100.0
    return value


def _split_row(raw: Dict[Any, Any]) -> Tuple[Dict[str, str], Dict[str, str]]:
    fields: Dict[str, str] = {}
    category_cols: Dict[str, str] = {}
    for key, value in raw.items():
        if key is None:
            continue
        text = "" if value is None else str(value).strip()
        match = _CATEGORY_HEADER.match(str(key))
        if match:
            if text:
                category_cols[match.group(1)] = text
            continue
        canonical = COLUMN_ALIASES.get(_normalize_header(str(key)))
        if canonical is None:
            continue
        if canonical not in fields or not fields[canonical]:
            fields[canonical] = text
    return fields, category_cols


def _parse_categories(fields: Dict[str, str], category_cols: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    raw = fields.get("categories", "")
    if raw:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {}
            for part in re.split(r"[;|,]", raw):
                if ":" in part or "=" in part:
                    key, _, value = re.split(r"[:=]", part, maxsplit=1)
                    parsed[key.strip()] = value.strip()
        if not isinstance(parsed, dict):
            raise ValueError("categories must be a name:ratio mapping")
        for name, value in parsed.items():
            categories[str(name).strip()] = _parse_ratio(value, f"category {name}")
    for name, value in category_cols.items():
        categories[name] = _parse_ratio(value, f"category {name}")
    return categories


def _row_to_project(fields: Dict[str, str], category_cols: Dict[str, str]) -> Project:
    name = fields.get("name", "").strip()
    if not name:
        raise ValueError("store name is missing")

    def num(field: str) -> float:
        value = _parse_number(fields.get(field, ""), field)
        return 0.0 if value is None else value

    project = Project(
        name=name,
        city=fields.get("city", "").strip(),
        area=fields.get("area", "").strip(),
        business_circle_type=fields.get("business_circle_type", "").strip(),
        longitude=num("longitude"),
        latitude=num("latitude"),
        categories=_parse_categories(fields, category_cols),
        avg_item_price=num("avg_item_price"),
        daily_customers=num("daily_customers"),
        conversion_rate=num("conversion_rate"),
        ingredient_cost_ratio=num("ingredient_cost_ratio"),
        packaging_cost_ratio=num("packaging_cost_ratio"),
        monthly_rent=num("monthly_rent"),
        monthly_labor_cost=num("monthly_labor_cost"),
        monthly_marketing_cost=num("monthly_marketing_cost"),
        commission_rate=num("commission_rate"),
        platform_fee_rate=num("platform_fee_rate"),
        initial_investment=num("initial_investment"),
    )
    for field in EXTRA_DEFAULTS:
        value = _parse_number(fields.get(field, ""), field)
        if value is not None:
            setattr(project, field, value)
    return project


def _key_metrics(projects: List[Project]) -> Dict[str, float]:
    if not projects:
        return {}
    count = len(projects)
    return {
        "average_item_price": sum(p.avg_item_price for p in projects) / count,
        "average_daily_customers": sum(p.daily_customers for p in projects) / count,
        "average_conversion_rate": sum(p.conversion_rate for p in projects) / count,
        "average_monthly_rent": sum(p.monthly_rent for p in projects) / count,
        "average_initial_investment": sum(p.initial_investment for p in projects) / count,
    }


def import_projects_from_csv(csv_path) -> Tuple[List[Project], Dict[str, Any]]:
    """Import projects from a CSV file.

    Returns (projects, import_record). The import_record mirrors the ImportRecord
    concept: id, source file, timestamp, row count, status, errors and key metrics.
    """
    path = Path(csv_path)
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    rows = frame.to_dict("records")

    projects: List[Project] = []
    errors: List[str] = []
    for index, raw_row in enumerate(rows, start=2):  # header is line 1
        try:
            fields, category_cols = _split_row(raw_row)
            projects.append(_row_to_project(fields, category_cols))
        except ValueError as exc:
            errors.append(f"row {index}: {exc}")

    if projects and not errors:
        status = "success"
    elif projects:
        status = "partial"
    else:
        status = "failed"

    record: Dict[str, Any] = {
        "import_id": uuid.uuid4().hex,
        "source_file": str(path),
        "imported_at": datetime.now().isoformat(timespec="seconds"),
        "row_count": len(rows),
        "imported_count": len(projects),
        "status": status,
        "errors": errors,
        "key_metrics": _key_metrics(projects),
    }
    return projects, record
