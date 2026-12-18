"""Bulk CSV import of projects using src/data/template.csv as the template.

Column names are matched case-insensitively; spaces and hyphens are treated as
underscores. Each field accepts a set of aliases. Category proportions can be
given as ``category_<name>`` columns (e.g. ``category_coffee``) or as a single
``categories`` column such as ``Coffee:0.4;Tea:0.3``. Ratio values written as
percentages (e.g. ``35``) are converted to fractions automatically.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Union

import pandas as pd

from ..config import TEMPLATE_PATH
from .project_models import Project, parse_categories_text

_FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("project_name", "store_name", "store"),
    "city": ("city_name",),
    "area": ("region", "district", "area_name"),
    "business_circle_type": ("business_district_type", "business_district", "circle_type", "district_type"),
    "longitude": ("lng", "lon"),
    "latitude": ("lat",),
    "avg_item_price": ("average_item_price", "unit_price", "avg_price", "customer_unit_price"),
    "daily_customers": ("daily_traffic", "daily_customer_count", "daily_customer_flow"),
    "conversion_rate": ("in_store_conversion_rate", "conversion"),
    "ingredient_cost_ratio": ("ingredient_ratio", "ingredient_cost_rate"),
    "packaging_cost_ratio": ("packaging_ratio", "packaging_cost_rate"),
    "monthly_rent": ("rent", "rent_monthly"),
    "monthly_labor_cost": ("labor_cost", "monthly_labor", "labor", "core_salaries", "salaries"),
    "monthly_marketing_cost": ("marketing_cost", "promotion_cost", "marketing"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("delivery_platform_fee_rate", "platform_fee"),
    "initial_investment": ("investment", "capex"),
    "platform_subsidy_rate": ("subsidy_rate",),
    "price_elasticity": ("price_elasticity_coefficient", "elasticity"),
    "category_influence_factor": ("influence_factor",),
}

_NUMERIC_FIELDS = {
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
    "platform_subsidy_rate", "price_elasticity", "category_influence_factor",
}
_RATIO_FIELDS = {
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate", "platform_subsidy_rate",
}
_REQUIRED_NUMERIC = {
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
}
_RESERVED_COLUMNS = set(_FIELD_ALIASES) | {a for v in _FIELD_ALIASES.values() for a in v}
_KEY_METRICS = (
    "avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio",
    "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost", "commission_rate",
    "platform_fee_rate", "initial_investment",
)


def normalize_column_name(name: str) -> str:
    cleaned = str(name).replace("\ufeff", "").strip().lower()
    return re.sub(r"[\s\-]+", "_", cleaned)


def _parse_number(raw: str) -> Optional[float]:
    text = str(raw).strip().replace(",", "")
    if not text:
        return None
    is_percent = text.endswith("%")
    text = text.rstrip("%").strip()
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"not a number: {raw!r}")
    return value / 100.0 if is_percent else value


def build_column_mapping(columns: List[str]) -> Dict[str, str]:
    """Map Project field name -> normalized CSV column name."""
    available = set(columns)
    mapping: Dict[str, str] = {}
    for field_name, aliases in _FIELD_ALIASES.items():
        for candidate in (field_name,) + tuple(aliases):
            if candidate in available:
                mapping[field_name] = candidate
                break
    return mapping


def find_category_columns(columns: List[str]) -> Dict[str, str]:
    """Map CSV column -> category name for ``category_<name>`` style columns."""
    result: Dict[str, str] = {}
    for column in columns:
        if column in _RESERVED_COLUMNS or column == "categories":
            continue
        if column.startswith(("category_", "cat_")):
            prefix_len = len("category_") if column.startswith("category_") else len("cat_")
            name = re.sub(r"_(ratio|proportion|share|pct|percent)$", "", column[prefix_len:])
            if name:
                result[column] = name
    return result


def _row_to_project(row: Mapping[str, str], mapping: Mapping[str, str],
                    category_columns: Mapping[str, str], row_no: int) -> Project:
    values: Dict[str, object] = {}
    for field_name, column in mapping.items():
        raw = str(row.get(column, "") or "").strip()
        if raw == "":
            continue
        if field_name in _NUMERIC_FIELDS:
            try:
                number = _parse_number(raw)
            except ValueError as exc:
                raise ValueError(f"row {row_no}: {field_name} {exc}") from None
            if field_name in _RATIO_FIELDS and number is not None and number > 1:
                number = number / 100.0
            values[field_name] = number
        else:
            values[field_name] = raw

    categories: Dict[str, float] = {}
    raw_categories = str(row.get("categories", "") or "").strip()
    if raw_categories:
        categories.update(parse_categories_text(raw_categories))
    for column, category_name in category_columns.items():
        raw = str(row.get(column, "") or "").strip()
        if raw == "":
            continue
        try:
            number = _parse_number(raw)
        except ValueError as exc:
            raise ValueError(f"row {row_no}: category {category_name} {exc}") from None
        if number is not None and number > 1:
            number /= 100.0
        categories[category_name] = number

    missing = [f for f in sorted(_REQUIRED_NUMERIC) if values.get(f) is None]
    if missing:
        raise ValueError(f"row {row_no}: missing required values: {', '.join(missing)}")

    values.setdefault("name", f"store_{row_no}")
    values.setdefault("city", "")
    values.setdefault("area", "")
    values.setdefault("business_circle_type", "")
    values["categories"] = categories
    return Project(**values)  # type: ignore[arg-type]


def import_projects_from_csv(path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import every data row of a CSV file as a Project."""
    csv_path = Path(path) if path else TEMPLATE_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [normalize_column_name(c) for c in frame.columns]
    columns = list(frame.columns)
    mapping = build_column_mapping(columns)
    category_columns = find_category_columns(columns)
    projects: List[Project] = []
    for row_no, record in enumerate(frame.to_dict("records"), start=1):
        row = {str(k): ("" if v is None else str(v)) for k, v in record.items()}
        if all(value.strip() == "" for value in row.values()):
            continue
        projects.append(_row_to_project(row, mapping, category_columns, row_no))
    return projects


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Key metrics extracted from an imported project for display."""
    return {name: float(getattr(project, name)) for name in _KEY_METRICS}
