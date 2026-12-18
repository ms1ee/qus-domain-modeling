"""Bulk CSV import of project records; src/data/template.csv is the reference template."""

from __future__ import annotations

import csv
import json
import re
import sys
from dataclasses import fields
from pathlib import Path

from .project_models import NUMERIC_FIELDS, Project
from .project_storage import DATA_DIR

DEFAULT_TEMPLATE = DATA_DIR / "template.csv"

PROJECT_FIELDS = {item.name for item in fields(Project)}
CATEGORY_PREFIXES = ("category_", "cat_")

# Alternative header names accepted during import (normalized to lowercase snake_case).
HEADER_ALIASES = {
    "store_name": "name",
    "project_name": "name",
    "store": "name",
    "district": "area",
    "region": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "circle_type": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "long": "longitude",
    "lat": "latitude",
    "avg_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "customers": "daily_customers",
    "conversion": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labour_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "marketing": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
    "capex": "initial_investment",
}


def _canonical_header(raw: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", str(raw).strip().lower()).strip("_")
    return HEADER_ALIASES.get(normalized, normalized)


def _parse_number(text: str, label: str) -> float:
    cleaned = str(text).strip().replace(",", "")
    try:
        if cleaned.endswith("%"):
            return float(cleaned[:-1]) / 100.0
        return float(cleaned)
    except ValueError:
        raise ValueError(f"{label} must be a number, got {text!r}") from None


def _row_to_project(row: dict, line_no: int) -> Project:
    values: dict[str, str] = {}
    categories: dict[str, float] = {}
    raw_categories = ""

    for raw_key, raw_value in row.items():
        if raw_key is None:
            continue  # extra unnamed columns
        key = _canonical_header(raw_key)
        value = "" if raw_value is None else str(raw_value).strip()
        prefix = next((p for p in CATEGORY_PREFIXES if key.startswith(p)), None)
        if prefix is not None:
            if value:
                categories[key[len(prefix):]] = _parse_number(value, key)
        elif key == "categories":
            raw_categories = value
        elif key in PROJECT_FIELDS:
            values[key] = value

    if raw_categories:
        try:
            parsed = json.loads(raw_categories)
        except ValueError:
            raise ValueError("categories column must contain a JSON object") from None
        if not isinstance(parsed, dict):
            raise ValueError("categories column must contain a JSON object")
        for key, value in parsed.items():
            categories[str(key)] = _parse_number(str(value), f"category '{key}'")

    kwargs: dict = {"categories": categories}
    for name in PROJECT_FIELDS - {"categories"}:
        if name not in values:
            # Column absent from the file: numeric defaults to 0, text to empty.
            kwargs[name] = 0.0 if name in NUMERIC_FIELDS else ""
            continue
        raw = values[name]
        if name in NUMERIC_FIELDS:
            if raw == "":
                raise ValueError(f"'{name}' is empty")
            kwargs[name] = _parse_number(raw, name)
        else:
            kwargs[name] = raw
    try:
        return Project(**kwargs)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: {exc}") from None


def import_projects_from_csv(path: str | Path | None = None) -> list[Project]:
    """Import projects from a CSV file. Invalid rows are skipped with a message on stderr."""
    csv_path = Path(path) if path else DEFAULT_TEMPLATE
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    projects: list[Project] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for line_no, row in enumerate(reader, start=2):
            texts = [v for v in row.values() if isinstance(v, str)]
            if not any(text.strip() for text in texts):
                continue  # blank line
            try:
                projects.append(_row_to_project(row, line_no))
            except ValueError as exc:
                print(f"[csv] skipped row: {exc}", file=sys.stderr)
    return projects
