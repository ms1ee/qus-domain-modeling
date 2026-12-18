"""Bulk CSV import of store projects using src/data/template.csv as the template."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import TEMPLATE_PATH, Project, parse_category_text

_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": ("business_circle_type", "business_district_type", "business_circle", "district_type"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "item_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}
_TEXT_FIELDS = ("city", "area")
_NUMERIC_FIELDS = (
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
)
_RATIO_FIELDS = (
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate",
)
_CATEGORY_PREFIXES = ("category_", "cat_")


def _normalize_column(column: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(column).strip().lower()).strip("_")


def _parse_number(text: Any, default: float = 0.0) -> float:
    if text is None:
        return default
    raw = str(text).strip().replace(",", "")
    if raw == "" or raw.lower() in ("nan", "none", "null"):
        return default
    is_percent = raw.endswith("%")
    if is_percent:
        raw = raw[:-1]
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"cannot parse number {text!r}") from exc
    return value / 100.0 if is_percent else value


def _lookup(record: dict[str, str], field: str) -> str:
    for alias in _COLUMN_ALIASES.get(field, (field,)):
        value = record.get(alias, "")
        if value not in ("", None):
            return value
    return ""


def _extract_categories(record: dict[str, str]) -> dict[str, float]:
    categories: dict[str, float] = {}
    for column, value in record.items():
        for prefix in _CATEGORY_PREFIXES:
            if column.startswith(prefix) and value != "":
                try:
                    categories[column[len(prefix):]] = _parse_number(value)
                except ValueError:
                    pass
                break
    if not categories and record.get("categories", ""):
        categories = parse_category_text(record["categories"])
    return categories


def _row_to_project(record: dict[str, str], index: int, stem: str) -> Project:
    name = _lookup(record, "name") or f"{stem}_{index + 1}"
    numbers: dict[str, float] = {}
    try:
        for field in _NUMERIC_FIELDS:
            value = _parse_number(_lookup(record, field))
            if field in _RATIO_FIELDS and value > 1.0:
                value /= 100.0
            numbers[field] = value
    except ValueError as exc:
        raise ValueError(f"Row {index + 2}: {exc}") from exc
    return Project(
        name=name,
        city=_lookup(record, "city"),
        area=_lookup(record, "area"),
        business_circle_type=(_lookup(record, "business_circle_type") or "other").lower(),
        categories=_extract_categories(record),
        **numbers,
    )


def import_projects_from_csv(path: str | Path | None = None) -> list[Project]:
    """Import one project per data row. Defaults to src/data/template.csv."""
    csv_path = Path(path) if path else TEMPLATE_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [_normalize_column(c) for c in df.columns]
    projects: list[Project] = []
    for index, (_, row) in enumerate(df.iterrows()):
        record = {column: str(row[column]).strip() for column in df.columns}
        if not any(record.values()):
            continue
        projects.append(_row_to_project(record, index, csv_path.stem))
    return projects


def summarize_projects(projects: list[Project]) -> dict[str, float]:
    """Key metrics automatically extracted from imported projects."""
    if not projects:
        return {"count": 0.0}
    n = float(len(projects))

    def average(attribute: str) -> float:
        return sum(float(getattr(p, attribute)) for p in projects) / n

    return {
        "count": n,
        "avg_item_price": average("avg_item_price"),
        "avg_daily_customers": average("daily_customers"),
        "avg_conversion_rate": average("conversion_rate"),
        "avg_initial_investment": average("initial_investment"),
    }
