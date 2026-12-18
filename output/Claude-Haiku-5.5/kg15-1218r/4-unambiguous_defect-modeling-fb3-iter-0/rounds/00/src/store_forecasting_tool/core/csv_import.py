"""Bulk project import from CSV files using src/data/template.csv as the template."""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .project_models import Project, parse_category_text

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("name", "store_name", "project_name"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type", "district_type"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity": ("price_elasticity", "price_elasticity_coefficient"),
    "category_influence": ("category_influence", "category_influence_factor"),
    "categories": ("categories",),
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
REQUIRED_NUMERIC_FIELDS = (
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
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)


def read_template_columns(path: Optional[Path] = None) -> List[str]:
    """Return the column names defined by the import template."""
    template = Path(path) if path is not None else TEMPLATE_PATH
    with open(template, newline="", encoding="utf-8-sig") as fh:
        header = next(csv.reader(fh), [])
    return [h.strip() for h in header if h and h.strip()]


def _normalize_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", header.strip().lower())


def _to_number(raw: object, is_ratio: bool = False) -> float:
    text = str(raw).strip().replace(",", "")
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    value = float(text)
    if is_percent:
        return value / 100.0
    if is_ratio and value > 1.0:
        # Heuristic: ratios typed as percentages (e.g. 35 for 35%).
        return value / 100.0
    return value


def _value(row: Dict[str, str], headers: Dict[str, str], field: str) -> Optional[str]:
    for alias in FIELD_ALIASES[field]:
        original = headers.get(alias)
        if original is None:
            continue
        raw = row.get(original)
        if raw is not None and str(raw).strip() != "":
            return str(raw)
    return None


def _categories_from_row(row: Dict[str, str], headers: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    known = {alias for aliases in FIELD_ALIASES.values() for alias in aliases}
    for norm, original in headers.items():
        raw = row.get(original)
        if raw is None or str(raw).strip() == "":
            continue
        if norm.startswith("category_") and norm not in known:
            categories[norm[len("category_"):]] = _to_number(raw, is_ratio=True)
        elif norm == "categories":
            categories.update(parse_category_text(str(raw)))
    if not categories:
        raise ValueError("no category proportions found in row")
    return categories


def _row_to_project(row: Dict[str, str], headers: Dict[str, str]) -> Project:
    values: Dict[str, object] = {}
    for field in FIELD_ALIASES:
        if field == "categories":
            continue
        raw = _value(row, headers, field)
        if field in TEXT_FIELDS:
            values[field] = "" if raw is None else raw.strip()
            continue
        if raw is None:
            continue
        values[field] = _to_number(raw, is_ratio=field in RATIO_FIELDS)

    if not values.get("name"):
        raise ValueError("store name is empty")
    for field in REQUIRED_NUMERIC_FIELDS:
        if values.get(field) is None:
            raise ValueError(f"missing value for required column '{field}'")

    values.setdefault("city", "")
    values.setdefault("area", "")
    values.setdefault("business_circle_type", "")
    values.setdefault("longitude", 0.0)
    values.setdefault("latitude", 0.0)
    values["categories"] = _categories_from_row(row, headers)
    return Project(**values)  # type: ignore[arg-type]


def import_projects_from_csv(csv_path: str) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns ``(projects, errors)``; rows that cannot be parsed are skipped and
    described in ``errors``. Raises OSError if the file cannot be read and
    ValueError if it has no header row.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    projects: List[Project] = []
    errors: List[str] = []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row")
        headers = {_normalize_header(h): h for h in reader.fieldnames if h and h.strip()}
        for line_no, row in enumerate(reader, start=2):
            try:
                projects.append(_row_to_project(row, headers))
            except (ValueError, TypeError) as exc:
                errors.append(f"line {line_no}: {exc}")
    return projects, errors
