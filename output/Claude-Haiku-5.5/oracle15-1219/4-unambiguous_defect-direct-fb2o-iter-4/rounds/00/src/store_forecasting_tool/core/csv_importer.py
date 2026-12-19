"""Bulk project import from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from .project_models import PROJECT_FIELDS, Project, parse_category_text
from .validators import has_errors, validate_project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

COLUMN_ALIASES: dict[str, str] = {
    "project_name": "name",
    "store_name": "name",
    "store": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "lat": "latitude",
    "avg_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "daily_customer_flow": "daily_customers",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "investment": "initial_investment",
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
NUMERIC_FIELDS = tuple(
    f for f in PROJECT_FIELDS if f not in TEXT_FIELDS and f != "categories"
)


def _normalise_header(header: str) -> str:
    key = re.sub(r"[\s\-]+", "_", str(header).strip().lower())
    return COLUMN_ALIASES.get(key, key)


def _parse_number(text: str) -> float | None:
    raw = str(text).strip().replace(",", "")
    if raw == "":
        return None
    is_percent = raw.endswith("%")
    value = float(raw.rstrip("%"))
    return value / 100.0 if is_percent else value


def _parse_categories(row: dict[str, str]) -> dict[str, float]:
    categories: dict[str, float] = {}
    raw = row.get("categories", "").strip()
    if raw:
        try:
            parsed = json.loads(raw)
            categories = {str(k).strip(): float(v) for k, v in parsed.items()}
        except (json.JSONDecodeError, AttributeError):
            categories = parse_category_text(raw.replace(";", ","))
    for column, value in row.items():
        if column.startswith("category_") and str(value).strip():
            name = column[len("category_"):]
            parsed_value = _parse_number(value)
            if parsed_value is not None:
                categories[name] = parsed_value
    categories = {k: v for k, v in categories.items() if v != 0}
    total = sum(categories.values())
    if total > 1.5:  # values given as percentages, e.g. 50 / 30 / 20
        categories = {k: v / 100.0 for k, v in categories.items()}
    return categories


def import_projects_from_csv(csv_path: str | Path | None = None) -> list[Project]:
    """Import projects from a CSV file, extracting the key parameters of each row.

    Rows without a store name are skipped. All invalid rows are reported together
    with their line numbers in a single ValueError.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalise_header(column) for column in frame.columns]

    projects: list[Project] = []
    problems: list[str] = []
    for line_no, record in enumerate(frame.to_dict(orient="records"), start=2):
        row = {str(k): ("" if v is None else str(v).strip()) for k, v in record.items()}
        name = row.get("name", "")
        if not name:
            continue
        try:
            kwargs: dict[str, object] = {}
            for field in TEXT_FIELDS:
                kwargs[field] = row.get(field, "")
            for field in NUMERIC_FIELDS:
                value = _parse_number(row.get(field, ""))
                kwargs[field] = 0.0 if value is None else value
            categories = _parse_categories(row)
            project = Project(categories=categories, **kwargs)
        except (ValueError, TypeError) as exc:
            problems.append(f"line {line_no} ({name}): {exc}")
            continue

        messages = validate_project(project)
        if has_errors(messages):
            for message in messages:
                if message.startswith("ERROR:"):
                    problems.append(f"line {line_no} ({name}): {message[len('ERROR: '):]}")
            continue
        projects.append(project)

    if problems:
        raise ValueError("CSV import failed:\n" + "\n".join(problems))
    return projects
