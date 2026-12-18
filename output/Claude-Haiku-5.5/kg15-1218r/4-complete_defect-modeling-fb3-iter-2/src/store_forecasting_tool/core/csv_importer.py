"""Bulk import of store projects from CSV, using src/data/template.csv as template."""

from __future__ import annotations

import csv
import re
from pathlib import Path

from .config import RATE_FIELDS, TEMPLATE_CSV_PATH
from .project_models import Project

FIELD_ALIASES = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type", "district_type", "circle_type"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_passenger_flow", "passenger_flow"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}
CATEGORY_COLUMN = "categories"
CATEGORY_PREFIX = "category_"


def _to_float(text: str, label: str) -> float:
    try:
        return float(text.replace(",", "").strip())
    except ValueError as exc:
        raise ValueError(f"'{label}' is not a number: {text!r}") from exc


def _resolve(row: dict, field: str) -> str:
    for alias in FIELD_ALIASES[field]:
        if row.get(alias):
            return row[alias]
    raise ValueError(f"missing value for '{field}'")


def _parse_categories(row: dict) -> dict:
    pairs: list[tuple[str, float]] = []
    if row.get(CATEGORY_COLUMN):
        for item in re.split(r"[;|]", row[CATEGORY_COLUMN]):
            if not item.strip():
                continue
            if ":" not in item:
                raise ValueError(f"category entry must look like 'name:ratio', got {item!r}")
            name, ratio = item.rsplit(":", 1)
            pairs.append((name.strip(), _to_float(ratio, "category ratio")))
    else:
        for key, value in row.items():
            if key.startswith(CATEGORY_PREFIX) and value:
                label = key[len(CATEGORY_PREFIX):].replace("_", " ")
                pairs.append((label, _to_float(value, key)))
    if not pairs:
        raise ValueError("no category composition provided")
    total = sum(ratio for _, ratio in pairs)
    if total > 1.5:  # percentages were given
        pairs = [(name, ratio / 100.0) for name, ratio in pairs]
    return dict(pairs)


def _row_to_project(row: dict) -> Project:
    values = {}
    for field in ("name", "city", "area", "business_circle_type"):
        values[field] = _resolve(row, field)
    for field in (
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
    ):
        number = _to_float(_resolve(row, field), field)
        if field in RATE_FIELDS and number > 1:  # rates given as percentages
            number /= 100.0
        values[field] = number
    values["categories"] = _parse_categories(row)
    return Project(**values)


def import_projects_from_csv(csv_path: Path | str | None = None) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Returns (projects, error_messages). Rows that cannot be parsed are
    reported in error_messages and skipped.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    projects: list[Project] = []
    errors: list[str] = []
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for line_no, raw_row in enumerate(reader, start=2):
            row = {
                (key or "").strip().lower(): (value or "").strip()
                for key, value in raw_row.items()
                if key
            }
            if not any(row.values()):
                continue
            try:
                projects.append(_row_to_project(row))
            except ValueError as exc:
                errors.append(f"line {line_no}: {exc}")
    return projects, errors
