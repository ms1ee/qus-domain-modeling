"""Bulk CSV import of projects, using src/data/template.csv as the template."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from .paths import TEMPLATE_PATH
from .project_models import (
    NUMERIC_FIELDS,
    OPTIONAL_NUMERIC_FIELDS,
    RATE_FIELDS,
    TEXT_FIELDS,
    Project,
)

# Alternative column headers accepted for each project field.
FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("project_name", "store_name", "store"),
    "city": ("city_name",),
    "area": ("region", "district"),
    "business_circle_type": ("business_district_type", "business_district", "circle_type"),
    "longitude": ("lng", "lon", "long"),
    "latitude": ("lat",),
    "avg_item_price": ("average_item_price", "unit_price", "customer_unit_price", "avg_price"),
    "daily_customers": ("daily_customer_count", "daily_traffic"),
    "conversion_rate": ("in_store_conversion_rate", "conversion"),
    "ingredient_cost_ratio": ("ingredient_ratio", "food_cost_ratio", "ingredient_cost"),
    "packaging_cost_ratio": ("packaging_ratio", "packaging_cost"),
    "monthly_rent": ("rent", "rent_monthly"),
    "monthly_labor_cost": ("labor_cost", "labor", "monthly_labor"),
    "monthly_marketing_cost": ("marketing_cost", "promotion_cost", "promotion"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee",),
    "initial_investment": ("investment", "capex"),
    "subsidy_rate": ("platform_subsidy_rate",),
    "price_elasticity": ("price_elasticity_coefficient", "elasticity"),
    "category_influence": ("category_influence_factor",),
    "equipment_depreciation_years": ("depreciation_years",),
}

CATEGORY_PREFIXES = ("category_", "cat_")
REQUIRED_NUMERIC_FIELDS = ("avg_item_price", "daily_customers", "conversion_rate")


def _normalize_column(name: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def _read_table(path: Path) -> pd.DataFrame:
    last_error: Optional[Exception] = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding, keep_default_na=False)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"Cannot decode CSV file {path}: {last_error}")


def _parse_number(raw: object, is_rate: bool = False) -> float:
    """Parse a numeric cell. Accepts '30%', '0.3', '30' (rates > 1 are treated as percent)."""
    text = str(raw).strip().replace(",", "")
    percent = text.endswith("%")
    if percent:
        text = text[:-1].strip()
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"'{raw}' is not a valid number.") from None
    if percent:
        value /= 100.0
    elif is_rate and value > 1.0:
        value /= 100.0
    return value


def normalize_categories(categories: Dict[str, float]) -> Dict[str, float]:
    """Scale category proportions so that they sum to 1."""
    if not categories:
        raise ValueError("No categories given.")
    if any(value < 0 for value in categories.values()):
        raise ValueError("Category proportions must not be negative.")
    total = sum(categories.values())
    if total <= 0:
        raise ValueError("Category proportions must sum to a positive value.")
    return {name: value / total for name, value in categories.items()}


def parse_categories_text(text: str) -> Dict[str, float]:
    """Parse 'main:0.5,side:0.3,beverage:0.2' (or a JSON object) into normalized proportions."""
    text = str(text).strip()
    if not text:
        raise ValueError("No categories given.")
    pairs: List[Tuple[str, object]] = []
    if text.startswith("{"):
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON for categories: {exc}") from None
        pairs = list(raw.items())
    else:
        for part in re.split(r"[;,|]", text):
            part = part.strip()
            if not part:
                continue
            if ":" in part:
                key, value = part.split(":", 1)
            elif "=" in part:
                key, value = part.split("=", 1)
            else:
                raise ValueError(f"Category '{part}' must be written as name:ratio.")
            pairs.append((key.strip(), value.strip()))
    categories: Dict[str, float] = {}
    for key, value in pairs:
        key = str(key).strip()
        if not key:
            raise ValueError("Category name must not be empty.")
        categories[key] = _parse_number(value, is_rate=True)
    return normalize_categories(categories)


def _row_value(row: pd.Series, columns: Dict[str, str], field_name: str) -> Optional[str]:
    for candidate in (field_name, *FIELD_ALIASES.get(field_name, ())):
        column = columns.get(candidate)
        if column is None:
            continue
        value = str(row[column]).strip()
        if value:
            return value
    return None


def import_projects_from_csv(path: Path = TEMPLATE_PATH) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Column names are matched case-insensitively (spaces/dashes become underscores),
    using field names or the aliases above. Categories can be given as a
    ``categories`` column (e.g. ``main:0.5,side:0.3``) or as ``category_<name>``
    columns. Key metrics (location, prices, costs, rates) are extracted per row.

    Returns ``(projects, errors)`` where ``errors`` describes skipped rows.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")
    table = _read_table(path)

    columns: Dict[str, str] = {}
    for original in table.columns:
        columns.setdefault(_normalize_column(original), original)

    known = set(TEXT_FIELDS) | set(NUMERIC_FIELDS) | {"categories"}
    for aliases in FIELD_ALIASES.values():
        known.update(aliases)
    category_columns = [
        (normalized, original)
        for normalized, original in columns.items()
        if normalized not in known and normalized.startswith(CATEGORY_PREFIXES)
    ]

    projects: List[Project] = []
    errors: List[str] = []
    for row_index in range(len(table)):
        row = table.iloc[row_index]
        line_no = row_index + 2  # header is line 1
        values = {f: _row_value(row, columns, f) for f in TEXT_FIELDS + NUMERIC_FIELDS}
        if all(value is None for value in values.values()):
            continue
        try:
            kwargs: Dict[str, object] = {}
            for field_name in TEXT_FIELDS:
                kwargs[field_name] = values[field_name] if values[field_name] is not None else ""
            if not kwargs["name"]:
                kwargs["name"] = f"store_{row_index + 1}"

            for field_name in NUMERIC_FIELDS:
                raw = values[field_name]
                if raw is None:
                    if field_name in REQUIRED_NUMERIC_FIELDS:
                        raise ValueError(f"missing required value '{field_name}'")
                    if field_name not in OPTIONAL_NUMERIC_FIELDS:
                        kwargs[field_name] = 0.0
                    continue
                kwargs[field_name] = _parse_number(raw, is_rate=field_name in RATE_FIELDS)

            categories_raw = _row_value(row, columns, "categories")
            if categories_raw:
                categories = parse_categories_text(categories_raw)
            else:
                collected: Dict[str, float] = {}
                for normalized, original in category_columns:
                    raw = str(row[original]).strip()
                    if not raw:
                        continue
                    cat_name = normalized
                    for prefix in CATEGORY_PREFIXES:
                        if normalized.startswith(prefix):
                            cat_name = normalized[len(prefix):] or normalized
                            break
                    collected[cat_name] = _parse_number(raw, is_rate=True)
                if not collected:
                    raise ValueError("no category proportions found")
                categories = normalize_categories(collected)

            projects.append(Project(categories=categories, **kwargs))
        except ValueError as exc:
            errors.append(f"Line {line_no}: {exc}")
    return projects, errors
