"""Bulk CSV import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    TEMPLATE_CSV_PATH,
    Project,
)

CATEGORY_PREFIXES = ("category_", "cat_")

COLUMN_ALIASES: Dict[str, tuple] = {
    "name": ("name", "store_name", "project_name", "project"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type", "business_circle", "district_type"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "customer_unit_price", "unit_price", "average_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "monthly_marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity": ("price_elasticity", "elasticity"),
    "category_influence_factor": ("category_influence_factor", "influence_factor"),
}

NUMERIC_DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 0.0,
    "daily_customers": 0.0,
    "conversion_rate": 0.0,
    "ingredient_cost_ratio": 0.0,
    "packaging_cost_ratio": 0.0,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}

RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)


def _normalize_header(header: Any) -> str:
    text = str(header).strip().lower()
    text = re.sub(r"[\s\-/()%]+", "_", text)
    return text.strip("_")


def _parse_number(raw: str, label: str, row_no: int, default: float) -> float:
    text = str(raw).strip()
    if text == "":
        return float(default)
    try:
        if text.endswith("%"):
            return float(text[:-1].replace(",", "").strip()) / 100.0
        return float(text.replace(",", ""))
    except ValueError as exc:
        raise ValueError(f"Row {row_no}: '{label}' is not numeric: {raw!r}") from exc


def import_projects_from_csv(path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import projects from a CSV file.

    Column headers are matched (case-insensitively) against the Project field
    names and common aliases. Category columns are named ``category_<name>``
    and hold the sales share of that category; shares are normalised to sum to 1.
    Rate columns given in percent (e.g. 30 or 30%) are converted to fractions.
    Missing optional numeric columns fall back to defaults.
    """
    csv_path = Path(path) if path is not None else TEMPLATE_CSV_PATH
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    normalized = {column: _normalize_header(column) for column in frame.columns}

    known_headers = {alias for aliases in COLUMN_ALIASES.values() for alias in aliases}
    mapping: Dict[str, str] = {}
    for field_name, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            match = next((col for col, norm in normalized.items() if norm == alias), None)
            if match is not None:
                mapping[field_name] = match
                break

    if "name" not in mapping:
        raise ValueError("CSV must contain a 'name' column (store name).")

    category_columns = {
        col: norm
        for col, norm in normalized.items()
        if norm not in known_headers and any(norm.startswith(prefix) for prefix in CATEGORY_PREFIXES)
    }

    projects: List[Project] = []
    for row_index, row in frame.iterrows():
        values = {col: str(row[col]).strip() for col in frame.columns}
        if all(value == "" for value in values.values()):
            continue
        row_no = int(row_index) + 2  # account for header line

        def get(field_name: str) -> str:
            column = mapping.get(field_name)
            return values.get(column, "") if column is not None else ""

        name = get("name")
        if not name:
            raise ValueError(f"Row {row_no}: store name is empty.")

        kwargs: Dict[str, Any] = {
            "name": name,
            "city": get("city"),
            "area": get("area"),
            "business_circle_type": get("business_circle_type") or "mixed",
        }
        for field_name, default in NUMERIC_DEFAULTS.items():
            value = _parse_number(get(field_name), field_name, row_no, default)
            if field_name in RATE_FIELDS and value > 1:
                value /= 100.0
            kwargs[field_name] = value

        raw_shares: Dict[str, float] = {}
        for column, label in category_columns.items():
            raw = values.get(column, "")
            if raw == "":
                continue
            share = _parse_number(raw, column, row_no, 0.0)
            if share < 0:
                raise ValueError(f"Row {row_no}: category share cannot be negative ({column}).")
            category_name = label
            for prefix in CATEGORY_PREFIXES:
                if category_name.startswith(prefix):
                    category_name = category_name[len(prefix):]
                    break
            if share > 0:
                raw_shares[category_name or column] = share

        total = sum(raw_shares.values())
        kwargs["categories"] = (
            {key: value / total for key, value in raw_shares.items()} if total > 0 else {}
        )
        projects.append(Project(**kwargs))

    return projects
