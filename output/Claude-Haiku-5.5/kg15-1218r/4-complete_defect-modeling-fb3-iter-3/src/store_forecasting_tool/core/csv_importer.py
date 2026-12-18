"""Bulk CSV import of store projects using src/data/template.csv as the reference template."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from ..config import TEMPLATE_PATH
from .project_models import (
    NUMERIC_FIELDS,
    OPTIONAL_FIELDS,
    RATIO_FIELDS,
    Project,
    parse_category_spec,
)

# Accepted header aliases (normalised: lower case, non-alphanumerics replaced by "_").
COLUMN_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("name", "store_name", "project_name", "store"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": ("business_circle_type", "business_district_type", "business_type", "circle_type"),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "average_price", "avg_price"),
    "daily_customers": ("daily_customers", "daily_customer_traffic", "daily_traffic", "traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labour_cost", "monthly_labour_cost"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "subsidy_rate": ("subsidy_rate", "platform_subsidy_rate"),
    "price_elasticity": ("price_elasticity", "price_elasticity_coefficient"),
    "category_influence_factor": ("category_influence_factor",),
    "categories": ("categories",),
}
REQUIRED_IMPORT_FIELDS = ("name", "avg_item_price", "daily_customers", "conversion_rate")
CATEGORY_PREFIXES = ("category_", "cat_")
_KNOWN_ALIASES = {alias for aliases in COLUMN_ALIASES.values() for alias in aliases}


@dataclass
class ImportResult:
    file_path: str
    status: str  # "success", "partial" or "failed"
    projects: List[Project] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    metrics: List[Dict[str, float]] = field(default_factory=list)
    imported_at: datetime = field(default_factory=datetime.now)


def _normalize_header(header: str) -> str:
    text = "".join(ch.lower() if ch.isalnum() else "_" for ch in str(header).strip())
    return "_".join(part for part in text.split("_") if part)


def _map_columns(columns) -> Tuple[Dict[str, str], Dict[str, str]]:
    normalized = {_normalize_header(c): c for c in columns}
    mapping: Dict[str, str] = {}
    for field_name, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[field_name] = normalized[alias]
                break
    category_cols: Dict[str, str] = {}
    for norm, original in normalized.items():
        if norm in _KNOWN_ALIASES:
            continue
        for prefix in CATEGORY_PREFIXES:
            if norm.startswith(prefix) and len(norm) > len(prefix):
                category_cols[norm[len(prefix):]] = original
                break
    return mapping, category_cols


def _parse_number(raw: str, is_ratio: bool) -> float:
    text = str(raw).strip().replace(",", "")
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    value = float(text)
    if is_percent:
        value /= 100.0
    elif is_ratio and value > 1.0:
        value /= 100.0
    return value


def _row_to_project(record: Dict[str, str], mapping: Dict[str, str], category_cols: Dict[str, str]) -> Project:
    def text(field_name: str) -> Optional[str]:
        column = mapping.get(field_name)
        if column is None:
            return None
        value = str(record.get(column, "")).strip()
        return value or None

    name = text("name")
    if not name:
        raise ValueError("store name is empty")
    kwargs: Dict[str, object] = {
        "name": name,
        "city": text("city") or "",
        "area": text("area") or "",
        "business_circle_type": text("business_circle_type") or "mixed",
    }
    for field_name in NUMERIC_FIELDS:
        raw = text(field_name)
        if raw is None:
            if field_name in REQUIRED_IMPORT_FIELDS:
                raise ValueError(f"{field_name} is empty")
            if field_name not in OPTIONAL_FIELDS:
                kwargs[field_name] = 0.0
            continue
        try:
            kwargs[field_name] = _parse_number(raw, field_name in RATIO_FIELDS)
        except ValueError:
            raise ValueError(f"{field_name} is not a number: '{raw}'") from None

    categories: Dict[str, float] = {}
    for suffix, column in category_cols.items():
        raw = str(record.get(column, "")).strip()
        if not raw:
            continue
        try:
            value = _parse_number(raw, True)
        except ValueError:
            raise ValueError(f"category '{suffix}' proportion is not a number: '{raw}'") from None
        if value > 0:
            categories[suffix.replace("_", " ").strip().title()] = value
    if not categories:
        spec = text("categories")
        if spec:
            categories = parse_category_spec(spec)
    if not categories:
        categories = {"General": 1.0}
    kwargs["categories"] = categories
    return Project(**kwargs)


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> ImportResult:
    """Import projects (one store per row) from a CSV file.

    Defaults to src/data/template.csv. Column names are matched through
    COLUMN_ALIASES; category columns are named ``category_<name>`` (or
    ``cat_<name>``) and may also be given as a single ``categories`` column
    such as ``Rice meals:0.5;Snacks:0.3``. Ratio values above 1 are read as
    percentages.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        return ImportResult(str(path), "failed", errors=[f"file not found: {path}"])
    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except Exception as exc:  # pandas raises several error types
        return ImportResult(str(path), "failed", errors=[f"cannot read CSV: {exc}"])

    frame.columns = [str(c).strip() for c in frame.columns]
    mapping, category_cols = _map_columns(frame.columns)
    missing = [f for f in REQUIRED_IMPORT_FIELDS if f not in mapping]
    if missing:
        return ImportResult(str(path), "failed", errors=[f"required columns missing: {', '.join(missing)}"])

    projects: List[Project] = []
    errors: List[str] = []
    metrics: List[Dict[str, float]] = []
    for row_no, record in enumerate(frame.to_dict(orient="records"), start=2):
        if all(str(v).strip() == "" for v in record.values()):
            continue
        try:
            project = _row_to_project(record, mapping, category_cols)
        except ValueError as exc:
            errors.append(f"row {row_no}: {exc}")
            continue
        projects.append(project)
        metrics.append({
            "name": project.name,
            "avg_item_price": project.avg_item_price,
            "daily_customers": project.daily_customers,
            "conversion_rate": project.conversion_rate,
            "initial_investment": project.initial_investment,
        })

    if not projects:
        status = "failed"
    elif errors:
        status = "partial"
    else:
        status = "success"
    return ImportResult(str(path), status, projects, errors, metrics)
