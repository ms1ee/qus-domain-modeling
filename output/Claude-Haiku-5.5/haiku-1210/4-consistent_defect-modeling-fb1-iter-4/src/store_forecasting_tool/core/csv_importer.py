"""Bulk CSV import of projects, using src/data/template.csv as the template."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Tuple

import pandas as pd

from .project_models import Project
from .settings import TEMPLATE_CSV_PATH
from .validation import validate_project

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
OPTIONAL_NUMERIC_FIELDS = ("subsidy_rate", "price_elasticity", "category_influence_factor")
REQUIRED_FIELDS = TEXT_FIELDS + NUMERIC_FIELDS

ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("project_name", "store_name", "store"),
    "area": ("region", "district"),
    "business_circle_type": ("business_district_type", "business_circle", "district_type"),
    "longitude": ("lng", "lon"),
    "latitude": ("lat",),
    "avg_item_price": ("average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_traffic", "daily_passing_customers"),
    "conversion_rate": ("in_store_conversion_rate",),
    "monthly_rent": ("rent",),
    "monthly_labor_cost": ("labor_cost", "labor"),
    "monthly_marketing_cost": ("marketing_cost", "marketing"),
    "initial_investment": ("investment",),
}


def _resolve_columns(columns: List[str]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for field in REQUIRED_FIELDS + OPTIONAL_NUMERIC_FIELDS:
        for candidate in (field,) + ALIASES.get(field, ()):
            if candidate in columns:
                mapping[field] = candidate
                break
    missing = [field for field in REQUIRED_FIELDS if field not in mapping]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")
    return mapping


def _to_number(raw, label: str) -> float:
    text = str(raw).strip().replace(",", "")
    if not text:
        raise ValueError(f"{label} is empty")
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"{label} is not numeric: {raw!r}") from None
    return value / 100.0 if is_percent else value


def _parse_category_text(text: str) -> Dict[str, float]:
    text = text.strip()
    if text.startswith("{"):
        data = json.loads(text)
        return {str(k).strip(): _to_number(v, str(k)) for k, v in data.items()}
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", text):
        if not part.strip():
            continue
        separator = ":" if ":" in part else "="
        if separator not in part:
            raise ValueError(f"invalid category item '{part.strip()}'")
        name, ratio = part.split(separator, 1)
        result[name.strip()] = _to_number(ratio, name.strip())
    if not result:
        raise ValueError("no category proportions provided")
    return result


def _parse_categories(row: Mapping[str, str], categories_col: Optional[str],
                      category_cols: Dict[str, str]) -> Dict[str, float]:
    if categories_col and str(row[categories_col]).strip():
        return _parse_category_text(str(row[categories_col]))
    result: Dict[str, float] = {}
    for category_name, column in category_cols.items():
        raw = str(row[column]).strip()
        if raw:
            result[category_name] = _to_number(raw, f"category_{category_name}")
    if not result:
        raise ValueError("no category proportions provided")
    return result


def _parse_row(row: Mapping[str, str], mapping: Dict[str, str], categories_col: Optional[str],
               category_cols: Dict[str, str]) -> Project:
    values: Dict[str, object] = {}
    for field in TEXT_FIELDS:
        values[field] = str(row[mapping[field]]).strip()
    if not values["name"]:
        raise ValueError("store name is empty")
    for field in NUMERIC_FIELDS:
        values[field] = _to_number(row[mapping[field]], field)
    categories = _parse_categories(row, categories_col, category_cols)
    project = Project(categories=categories, **values)
    for field in OPTIONAL_NUMERIC_FIELDS:
        if field in mapping and str(row[mapping[field]]).strip():
            setattr(project, field, _to_number(row[mapping[field]], field))
    return project


def import_projects_from_csv(file_path=None) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns (valid projects, list of row-level error messages). Rows that fail parsing
    or range validation are reported in the error list and skipped.
    """
    path = Path(file_path) if file_path else TEMPLATE_CSV_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [str(column).strip().lower() for column in frame.columns]
    columns = list(frame.columns)
    mapping = _resolve_columns(columns)

    categories_col = "categories" if "categories" in columns else None
    category_cols = {
        column[len("category_"):]: column
        for column in columns
        if column.startswith("category_") and column != "category_influence_factor"
    }

    projects: List[Project] = []
    errors: List[str] = []
    for index, row in frame.iterrows():
        line_no = int(index) + 2
        if not any(str(value).strip() for value in row.values):
            continue
        try:
            project = _parse_row(row, mapping, categories_col, category_cols)
            validate_project(project)
            projects.append(project)
        except (ValueError, KeyError) as exc:
            errors.append(f"line {line_no}: {exc}")
    return projects, errors
