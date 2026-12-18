"""Bulk CSV import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    TEMPLATE_CSV_PATH,
    Project,
    parse_category_text,
    parse_number_text,
)

REQUIRED_COLUMNS: tuple[str, ...] = (
    "name",
    "city",
    "area",
    "business_circle_type",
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

OPTIONAL_COLUMNS: tuple[str, ...] = (
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)

KNOWN_COLUMNS: frozenset[str] = frozenset(REQUIRED_COLUMNS + OPTIONAL_COLUMNS + ("categories",))

HEADER_ALIASES: dict[str, str] = {
    "project_name": "name",
    "store_name": "name",
    "store": "name",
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
    "unit_price": "avg_item_price",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "monthly_labor": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
    "subsidy_rate": "platform_subsidy_rate",
    "elasticity": "price_elasticity_coefficient",
    "category_factor": "category_influence_factor",
}


@dataclass
class ImportRecord:
    """Result of a bulk CSV import."""

    csv_file_path: str
    imported_at: datetime
    status: str = "pending"  # success / partial / failed
    projects: list[Project] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _normalize_header(header: Any) -> str:
    text = str(header).replace("\ufeff", "").strip().lower()
    text = re.sub(r"[^\w]+", "_", text)
    return text.strip("_")


def _parse_categories(row: dict[str, Any], columns: list[str]) -> dict[str, float]:
    raw = str(row.get("categories", "") or "").strip()
    if raw:
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("categories JSON must be an object")
            return {str(k): float(v) for k, v in data.items()}
        except json.JSONDecodeError:
            return parse_category_text(raw)
    result: dict[str, float] = {}
    for col in columns:
        if col.startswith("category_") and col not in KNOWN_COLUMNS:
            value = str(row.get(col, "") or "").strip()
            if value:
                result[col[len("category_"):]] = parse_number_text(value, col)
    if not result:
        raise ValueError("no category proportions found (use a 'categories' column or 'category_<name>' columns)")
    return result


def _row_to_project(row: dict[str, Any], columns: list[str]) -> Project:
    def get(key: str) -> str:
        return str(row.get(key, "") or "").strip()

    def number(key: str, required: bool = True, default: float | None = None) -> float:
        raw = get(key)
        if raw == "":
            if required:
                raise ValueError(f"missing value for '{key}'")
            return float(default if default is not None else 0.0)
        return parse_number_text(raw, key)

    name = get("name")
    if not name:
        raise ValueError("missing 'name'")

    return Project(
        name=name,
        city=get("city"),
        area=get("area"),
        business_circle_type=get("business_circle_type"),
        longitude=number("longitude"),
        latitude=number("latitude"),
        categories=_parse_categories(row, columns),
        avg_item_price=number("avg_item_price"),
        daily_customers=number("daily_customers"),
        conversion_rate=number("conversion_rate"),
        ingredient_cost_ratio=number("ingredient_cost_ratio"),
        packaging_cost_ratio=number("packaging_cost_ratio"),
        monthly_rent=number("monthly_rent"),
        monthly_labor_cost=number("monthly_labor_cost"),
        monthly_marketing_cost=number("monthly_marketing_cost"),
        commission_rate=number("commission_rate"),
        platform_fee_rate=number("platform_fee_rate"),
        initial_investment=number("initial_investment"),
        platform_subsidy_rate=number("platform_subsidy_rate", False, DEFAULT_PLATFORM_SUBSIDY_RATE),
        price_elasticity_coefficient=number("price_elasticity_coefficient", False, DEFAULT_PRICE_ELASTICITY),
        category_influence_factor=number("category_influence_factor", False, DEFAULT_CATEGORY_INFLUENCE_FACTOR),
    )


def import_projects_from_csv(csv_path: str | Path | None = None) -> ImportRecord:
    """Import projects from a CSV file.

    Headers are normalized (case-insensitive, spaces/hyphens become underscores) and
    common aliases are accepted. Defaults to src/data/template.csv.
    Each row is validated; invalid rows are reported in ImportRecord.errors and skipped.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    record = ImportRecord(csv_file_path=str(path), imported_at=datetime.now())

    if not path.exists():
        record.status = "failed"
        record.errors.append(f"CSV file not found: {path}")
        return record

    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except Exception as exc:  # pandas raises several exception types
        record.status = "failed"
        record.errors.append(f"cannot read CSV: {exc}")
        return record

    normalized_columns = [_normalize_header(c) for c in frame.columns]
    columns = [HEADER_ALIASES.get(c, c) for c in normalized_columns]
    frame.columns = columns

    missing = [c for c in REQUIRED_COLUMNS if c not in columns]
    if missing:
        record.status = "failed"
        record.errors.append("missing required columns: " + ", ".join(missing))
        return record

    for row_number, (_, series) in enumerate(frame.iterrows(), start=2):
        row = series.to_dict()
        if all(str(v).strip() == "" for v in row.values()):
            continue
        try:
            project = _row_to_project(row, columns)
            project.validate()  # hard errors raise; warnings are ignored during bulk import
        except ValueError as exc:
            record.errors.append(f"row {row_number}: {exc}")
            continue
        record.projects.append(project)

    if not record.errors and record.projects:
        record.status = "success"
    elif record.projects:
        record.status = "partial"
    else:
        record.status = "failed"
    return record
