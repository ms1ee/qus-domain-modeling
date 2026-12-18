"""Bulk CSV import of store projects using src/data/template.csv as the reference template."""

from __future__ import annotations

import csv
from pathlib import Path

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
    parse_category_text,
    parse_number,
)

DEFAULT_TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "store_name", "store", "project_name"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type", "business_circle", "business_district"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_traffic", "daily_customer_count"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "monthly_marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "subsidy_rate": ("subsidy_rate", "platform_subsidy_rate"),
    "price_elasticity": ("price_elasticity", "price_elasticity_coefficient"),
    "category_influence_factor": ("category_influence_factor", "category_factor"),
}

_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
_NUMERIC_FIELDS = (
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
    "subsidy_rate", "price_elasticity", "category_influence_factor",
)
_REQUIRED_NUMERIC = (
    "avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio",
    "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
)
_RATIO_FIELDS = (
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate",
    "platform_fee_rate", "subsidy_rate",
)
_DEFAULTS: dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}


def _normalize_header(header: str) -> str:
    return header.strip().lower().replace(" ", "_").replace("-", "_")


def _first(row: dict[str, str], aliases: tuple[str, ...]) -> str:
    for alias in aliases:
        value = row.get(alias, "")
        if value:
            return value
    return ""


def _row_to_project(row: dict[str, str], line_no: int) -> Project:
    raw = {field_name: _first(row, aliases) for field_name, aliases in _ALIASES.items()}
    kwargs: dict[str, object] = {}

    for field_name in _TEXT_FIELDS:
        kwargs[field_name] = raw[field_name] or ""
    if not kwargs["name"]:
        kwargs["name"] = f"store_row_{line_no}"
    if not kwargs["city"]:
        raise ValueError(f"row {line_no}: 'city' is required")

    for field_name in _NUMERIC_FIELDS:
        text = raw[field_name]
        if text == "":
            if field_name in _REQUIRED_NUMERIC:
                raise ValueError(f"row {line_no}: required field '{field_name}' is missing")
            kwargs[field_name] = _DEFAULTS[field_name]
            continue
        try:
            value = parse_number(text)
        except ValueError as exc:
            raise ValueError(f"row {line_no}: '{field_name}' is not a valid number: {text!r}") from exc
        if field_name in _RATIO_FIELDS and 1.0 < value <= 100.0:
            value = value / 100.0  # tolerate percentages written as plain numbers, e.g. 30 -> 0.30
        kwargs[field_name] = value

    try:
        categories = parse_category_text(row.get("categories", ""))
    except ValueError as exc:
        raise ValueError(f"row {line_no}: {exc}") from exc
    for key, value in row.items():
        if key.startswith("category_") and value:
            try:
                categories[key[len("category_"):]] = parse_number(value)
            except ValueError as exc:
                raise ValueError(f"row {line_no}: invalid category proportion {value!r}") from exc
    if not categories:
        raise ValueError(f"row {line_no}: no category proportions found")
    kwargs["categories"] = categories

    return Project(**kwargs)  # type: ignore[arg-type]


def import_projects_from_csv(csv_path: str | Path | None = None) -> list[Project]:
    """Read a CSV file and return the projects it describes.

    Column names are matched case-insensitively with common aliases. Category proportions may be
    given in a 'categories' column (e.g. 'Rice:0.4;Noodles:0.3;Drinks:0.3') or in 'category_<name>' columns.
    """
    path = Path(csv_path) if csv_path else DEFAULT_TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    projects: list[Project] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row")
        for line_no, raw_row in enumerate(reader, start=2):
            row = {
                _normalize_header(key): (value or "").strip()
                for key, value in raw_row.items()
                if key is not None
            }
            if not any(row.values()):
                continue
            projects.append(_row_to_project(row, line_no))
    return projects
