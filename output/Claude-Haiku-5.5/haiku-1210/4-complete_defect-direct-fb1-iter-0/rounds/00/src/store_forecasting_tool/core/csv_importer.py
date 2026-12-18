"""Bulk import of projects from CSV using src/data/template.csv as the template.

Columns are matched case-insensitively against the Project field names and a set of
common aliases. Category ratios are read either from columns named ``category_<name>``
or from a single ``categories`` column such as ``Rice:0.5;Noodles:0.3;Drinks:0.2``.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .project_models import (
    MONEY_FIELDS,
    OPTIONAL_DEFAULTS,
    RATIO_FIELDS,
    REQUIRED_FIELDS,
    TEXT_FIELDS,
    Project,
    parse_category_string,
    parse_number,
)

TEMPLATE_PATH: Path = Path(__file__).resolve().parents[2] / "data" / "template.csv"

COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": ("business_circle_type", "business_circle", "circle_type", "business_district_type"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "instore_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity": ("price_elasticity", "elasticity"),
    "category_influence_factor": ("category_influence_factor",),
    "operating_days_per_month": ("operating_days_per_month", "operating_days"),
    "depreciation_months": ("depreciation_months",),
}

_CATEGORY_PREFIX = "category_"
_KNOWN_FIELDS = set(COLUMN_ALIASES.keys())


def _normalize_column(name: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(name).strip().lower())


def _first_value(row: dict[str, str], aliases: tuple[str, ...]) -> str | None:
    for alias in aliases:
        if alias in row and row[alias] is not None and str(row[alias]).strip() != "":
            return str(row[alias]).strip()
    return None


def _parse_categories(row: dict[str, str]) -> dict[str, float]:
    categories: dict[str, float] = {}
    for column, raw in row.items():
        if not column.startswith(_CATEGORY_PREFIX) or column in _KNOWN_FIELDS:
            continue
        if raw is None or str(raw).strip() == "":
            continue
        category_name = column[len(_CATEGORY_PREFIX):]
        if not category_name:
            continue
        categories[category_name] = parse_number(str(raw))
    if not categories:
        combined = _first_value(row, ("categories", "category_mix", "category_composition"))
        if combined:
            categories = parse_category_string(combined)
    if categories and sum(categories.values()) > 1.0 + 1e-6 and sum(categories.values()) <= 100.5:
        categories = {key: value / 100.0 for key, value in categories.items()}
    return categories


def _row_to_kwargs(row: dict[str, str]) -> dict:
    kwargs: dict = {}
    for field_name, aliases in COLUMN_ALIASES.items():
        raw = _first_value(row, aliases)
        if raw is None:
            if field_name in OPTIONAL_DEFAULTS:
                continue
            if field_name in REQUIRED_FIELDS:
                raise ValueError(f"missing value for '{field_name}'")
            continue
        if field_name in TEXT_FIELDS:
            kwargs[field_name] = raw
        elif field_name in ("operating_days_per_month", "depreciation_months"):
            kwargs[field_name] = int(parse_number(raw))
        else:
            value = parse_number(raw)
            if field_name in RATIO_FIELDS and 1.0 < value <= 100.0:
                value /= 100.0
            kwargs[field_name] = value
    categories = _parse_categories(row)
    if not categories:
        raise ValueError("no category columns or 'categories' value found")
    kwargs["categories"] = categories
    return kwargs


def import_projects_from_csv(path: Path | str) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Returns (valid_projects, error_messages). Rows that fail validation are reported
    in the error list and skipped, so one bad row does not block the whole import.
    """
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    frame = pd.read_csv(csv_path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    frame.columns = [_normalize_column(column) for column in frame.columns]

    projects: list[Project] = []
    errors: list[str] = []
    for index, row in frame.iterrows():
        row_dict = {str(key): ("" if value is None else str(value)) for key, value in row.to_dict().items()}
        if all(value.strip() == "" for value in row_dict.values()):
            continue
        line_number = int(index) + 2  # header is line 1
        try:
            kwargs = _row_to_kwargs(row_dict)
            projects.append(Project(**kwargs))
        except (ValueError, KeyError, TypeError) as exc:
            errors.append(f"row {line_number}: {exc}")
    return projects, errors
