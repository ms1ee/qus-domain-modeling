"""Bulk import of store projects from CSV, using src/data/template.csv as the template."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List

import pandas as pd

from .project_models import Project, RATIO_FIELDS

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
TEMPLATE_PATH = DATA_DIR / "template.csv"

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price", "customer_unit_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "exposure", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "monthly_marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}
STRING_FIELDS = ("name", "city", "area", "business_circle_type")
NUMERIC_COLUMNS = (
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
REQUIRED_NUMERIC = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
)


def _normalize_header(header: object) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _parse_float(text: str, label: str, line_no: int) -> float:
    value_text = text.strip().replace(",", "")
    percent = value_text.endswith("%")
    if percent:
        value_text = value_text[:-1].strip()
    try:
        value = float(value_text)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: {label} must be numeric, got {text!r}") from exc
    return value / 100.0 if percent else value


def _parse_ratio(text: str, label: str, line_no: int) -> float:
    """Parse a ratio; accepts 0.3, 30% or 30 (interpreted as 30%)."""
    value = _parse_float(text, label, line_no)
    if value > 1.0 and not text.strip().endswith("%"):
        value /= 100.0
    return value


def _parse_categories(row: Dict[str, str], line_no: int) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for column, text in row.items():
        if column.startswith("category_") and column != "category_mix" and text:
            name = column[len("category_"):]
            categories[name] = _parse_ratio(text, f"category '{name}'", line_no)
    combined = row.get("categories") or row.get("category_mix") or ""
    for part in re.split(r"[;|]", combined):
        if ":" in part or "=" in part:
            name, _, text = re.split(r"[:=]", part, maxsplit=1)
            if name.strip() and text.strip():
                categories[name.strip()] = _parse_ratio(text, f"category '{name.strip()}'", line_no)
    return categories


def _row_to_project(row: Dict[str, str], line_no: int) -> Project:
    def text_of(field_name: str) -> str:
        for alias in FIELD_ALIASES[field_name]:
            if row.get(alias):
                return row[alias]
        return ""

    numeric: Dict[str, float] = {}
    for column in NUMERIC_COLUMNS:
        raw = text_of(column)
        if not raw:
            if column in REQUIRED_NUMERIC:
                raise ValueError(f"line {line_no}: required column '{column}' is missing or empty")
            numeric[column] = 0.0
        elif column in RATIO_FIELDS:
            numeric[column] = _parse_ratio(raw, column, line_no)
        else:
            numeric[column] = _parse_float(raw, column, line_no)

    kwargs = {
        "name": text_of("name") or f"store_{line_no}",
        "city": text_of("city"),
        "area": text_of("area"),
        "business_circle_type": text_of("business_circle_type"),
        "categories": _parse_categories(row, line_no),
    }
    kwargs.update(numeric)
    return Project(**kwargs)


def import_projects_from_csv(csv_path: object = TEMPLATE_PATH) -> List[Project]:
    """Read store rows from a CSV file and return the extracted Project objects."""
    path = Path(str(csv_path))
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_header(column) for column in frame.columns]
    projects: List[Project] = []
    for line_no, record in enumerate(frame.to_dict(orient="records"), start=2):
        row = {str(key): str(value).strip() for key, value in record.items()}
        if not any(row.values()):
            continue
        projects.append(_row_to_project(row, line_no))
    return projects
