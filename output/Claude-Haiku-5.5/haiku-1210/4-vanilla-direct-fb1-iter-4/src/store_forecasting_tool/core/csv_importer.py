"""Bulk import of projects from CSV, using src/data/template.csv as the reference template."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Union

import pandas as pd

from .constants import TEMPLATE_CSV_PATH
from .project_models import Project, parse_category_text

FIELD_ALIASES = {
    "name": ["name", "store_name", "project_name", "store"],
    "city": ["city"],
    "area": ["area", "region", "district"],
    "business_circle_type": ["business_circle_type", "business_district_type", "business_circle", "district_type"],
    "longitude": ["longitude", "lon", "lng"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "avg_price", "unit_price"],
    "daily_customers": ["daily_customers", "daily_customer_flow", "exposure", "daily_traffic"],
    "conversion_rate": ["conversion_rate", "order_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "marketing"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment"],
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
REQUIRED_FIELDS = ("name", "avg_item_price", "daily_customers")
DEFAULT_VALUES = {
    "city": "",
    "area": "",
    "business_circle_type": "",
    "longitude": 0.0,
    "latitude": 0.0,
    "conversion_rate": 0.40,
    "ingredient_cost_ratio": 0.33,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
}
CATEGORY_COLUMN_KEYS = ("categories", "category_mix", "category_composition")
CATEGORY_EXCLUDED = ("category_influence_factor",)


def _normalize_header(header) -> str:
    return re.sub(r"\s+", "_", str(header).strip().lower()).replace("-", "_")


def _parse_number(text: str) -> float:
    s = str(text).strip().replace(",", "")
    if s == "":
        raise ValueError("empty value")
    is_percent = s.endswith("%")
    if is_percent:
        s = s[:-1]
    value = float(s)
    return value / 100.0 if is_percent else value


def _extract_categories(row: Dict[str, str]) -> Dict[str, float]:
    for key in CATEGORY_COLUMN_KEYS:
        if key in row and str(row[key]).strip():
            return parse_category_text(row[key])
    categories: Dict[str, float] = {}
    for key, value in row.items():
        if not key.startswith("category_") or key in CATEGORY_EXCLUDED:
            continue
        if not str(value).strip():
            continue
        try:
            categories[key[len("category_"):]] = _parse_number(value)
        except ValueError:
            continue
    return categories


def _row_to_project(row: Dict[str, str], line_no: int) -> Project:
    values: Dict[str, object] = {}
    for field, aliases in FIELD_ALIASES.items():
        raw = None
        for alias in aliases:
            if alias in row and str(row[alias]).strip() != "":
                raw = row[alias]
                break
        if raw is None:
            if field in REQUIRED_FIELDS:
                raise ValueError(f"line {line_no}: required value '{field}' is missing")
            values[field] = DEFAULT_VALUES[field]
            continue
        if field in TEXT_FIELDS:
            values[field] = str(raw).strip()
        else:
            try:
                values[field] = _parse_number(raw)
            except ValueError as exc:
                raise ValueError(f"line {line_no}: '{field}' is not a valid number ({raw!r})") from exc

    categories = _extract_categories(row) or {"general": 1.0}
    return Project(categories=categories, **values)


def import_projects_from_csv(path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import projects from a CSV file. Defaults to src/data/template.csv.

    Column names are case-insensitive and aliases are accepted. Categories can be given
    as a 'categories' column (e.g. 'main:0.5;side:0.3;drink:0.2') or as separate
    'category_<name>' columns holding ratios.
    """
    csv_path = Path(path) if path else TEMPLATE_CSV_PATH
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    df.columns = [_normalize_header(c) for c in df.columns]
    projects: List[Project] = []
    for line_no, row in enumerate(df.to_dict("records"), start=2):
        row = {k: ("" if v is None else str(v)) for k, v in row.items()}
        projects.append(_row_to_project(row, line_no))
    return projects
