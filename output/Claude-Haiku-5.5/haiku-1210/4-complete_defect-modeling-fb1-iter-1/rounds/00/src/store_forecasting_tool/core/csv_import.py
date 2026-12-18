"""Bulk CSV import of projects using src/data/template.csv as the template.

Column headers are normalized (lower case, spaces/hyphens become underscores)
and matched against the field names or common aliases. Category proportions
are read either from a ``categories`` column (``Rice=0.5;Noodles=0.5``) or from
columns prefixed with ``category_`` / ``cat_`` (e.g. ``category_rice``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Union

import pandas as pd

from .project_models import (
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
    parse_category_text,
)

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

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
    "subsidy_rate",
    "price_elasticity",
)
REQUIRED_FIELDS = (
    "name",
    "city",
    "area",
    "business_circle_type",
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
)

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": ("business_circle_type", "business_district_type",
                             "circle_type", "business_district"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "subsidy_rate": ("subsidy_rate", "platform_subsidy_rate"),
    "price_elasticity": ("price_elasticity", "price_elasticity_coefficient"),
}

OPTIONAL_DEFAULTS: Dict[str, float] = {
    "ingredient_cost_ratio": 0.0,
    "packaging_cost_ratio": 0.0,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
}


@dataclass
class CsvImport:
    """Result of one CSV import run."""

    source_file_path: str
    imported_at: datetime
    status: str
    projects: List[Project] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    key_metrics: List[Dict[str, Any]] = field(default_factory=list)


def _normalize_column(name: Any) -> str:
    text = str(name).replace("\ufeff", "").strip().lower()
    return re.sub(r"[\s\-]+", "_", text)


def _map_columns(columns: Sequence[str]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in columns:
                mapping[field_name] = alias
                break
    return mapping


def _parse_number(text: str) -> float:
    cleaned = text.strip().replace(",", "")
    if cleaned.endswith("%"):
        return float(cleaned[:-1]) / 100.0
    return float(cleaned)


def _cell(row: Mapping[str, Any], mapping: Mapping[str, str], field_name: str) -> Optional[str]:
    column = mapping.get(field_name)
    if column is None:
        return None
    value = str(row[column]).strip()
    return value or None


def _parse_categories(row: Mapping[str, Any], columns: Sequence[str]) -> Dict[str, float]:
    if "categories" in columns:
        raw = str(row["categories"]).strip()
        if raw:
            return parse_category_text(raw)
    categories: Dict[str, float] = {}
    for column in columns:
        if "influence" in column:
            continue
        for prefix in ("category_", "cat_"):
            if column.startswith(prefix):
                text = str(row[column]).strip()
                if text:
                    try:
                        categories[column[len(prefix):]] = _parse_number(text)
                    except ValueError as exc:
                        raise ValueError(f"category column '{column}' is not numeric") from exc
                break
    return categories


def _row_to_project(row: Mapping[str, Any], columns: Sequence[str], mapping: Mapping[str, str]) -> Project:
    values: Dict[str, Any] = {}
    for field_name in TEXT_FIELDS:
        value = _cell(row, mapping, field_name)
        if value is None:
            raise ValueError(f"missing value for '{field_name}'")
        values[field_name] = value

    for field_name in NUMERIC_FIELDS:
        text = _cell(row, mapping, field_name)
        if text is None:
            if field_name in REQUIRED_FIELDS:
                raise ValueError(f"missing value for '{field_name}'")
            values[field_name] = OPTIONAL_DEFAULTS[field_name]
            continue
        try:
            values[field_name] = _parse_number(text)
        except ValueError as exc:
            raise ValueError(f"'{field_name}' is not numeric: {text!r}") from exc

    categories = _parse_categories(row, columns)
    if not categories:
        raise ValueError("no category proportions found (use a 'categories' column or 'category_*' columns)")

    try:
        return Project(categories=categories, **values)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc


def extract_key_metrics(project: Project) -> Dict[str, Any]:
    """Extract key cost and structure metrics from a project for the import summary."""
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    return {
        "name": project.name,
        "city": project.city,
        "monthly_fixed_costs": round(
            project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost, 2),
        "variable_cost_ratio": round(variable_ratio, 4),
        "category_count": len(project.categories),
        "category_total": round(sum(project.categories.values()), 4),
        "initial_investment": round(project.initial_investment, 2),
    }


def import_csv(csv_path: Optional[Union[str, Path]] = None) -> CsvImport:
    """Import projects from a CSV file (defaults to the bundled template)."""
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    imported_at = datetime.now()

    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        return CsvImport(str(path), imported_at, "failed", errors=[f"cannot read CSV: {exc}"])

    frame.columns = [_normalize_column(col) for col in frame.columns]
    columns = list(frame.columns)
    mapping = _map_columns(columns)

    missing = [name for name in REQUIRED_FIELDS if name not in mapping]
    if missing:
        return CsvImport(str(path), imported_at, "failed",
                         errors=[f"missing required columns: {', '.join(missing)}"])
    if frame.empty:
        return CsvImport(str(path), imported_at, "failed", errors=["CSV contains no data rows"])

    projects: List[Project] = []
    errors: List[str] = []
    for position, (_, row) in enumerate(frame.iterrows(), start=2):
        if all(str(value).strip() == "" for value in row.values):
            continue
        try:
            projects.append(_row_to_project(row, columns, mapping))
        except ValueError as exc:
            errors.append(f"line {position}: {exc}")

    if projects and not errors:
        status = "success"
    elif projects:
        status = "partial"
    else:
        status = "failed"

    return CsvImport(
        source_file_path=str(path),
        imported_at=imported_at,
        status=status,
        projects=projects,
        errors=errors,
        key_metrics=[extract_key_metrics(p) for p in projects],
    )
