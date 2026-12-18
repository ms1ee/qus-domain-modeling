"""Bulk import of projects from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from .paths import TEMPLATE_CSV_PATH
from .project_models import NUMERIC_FIELDS, PROJECT_FIELDS, Project
from .validation import RATIO_FIELDS, validate_project

HEADER_ALIASES: dict[str, str] = {
    "region": "area",
    "district_type": "business_circle_type",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "lat": "latitude",
    "price": "avg_item_price",
    "avg_price": "avg_item_price",
    "customers_per_day": "daily_customers",
    "daily_customer_flow": "daily_customers",
}


def normalize_header(header: Any) -> str:
    """Normalize a CSV header to a Project field name where possible."""
    key = re.sub(r"[\s\-]+", "_", str(header).strip().lower())
    return HEADER_ALIASES.get(key, key)


def _parse_categories(row: dict[str, Any]) -> dict[str, float]:
    categories: dict[str, float] = {}
    raw = str(row.get("categories", "") or "").strip()
    if raw:
        for part in re.split(r"[;|]", raw):
            part = part.strip()
            if not part:
                continue
            separator = ":" if ":" in part else "="
            if separator not in part:
                raise ValueError(f"invalid category entry '{part}', expected name:ratio")
            name, value = part.split(separator, 1)
            categories[name.strip()] = float(value)
    else:
        for key, value in row.items():
            if key.startswith("category_") and str(value).strip():
                categories[key[len("category_"):]] = float(value)
    if not categories:
        raise ValueError("no category proportions found")
    total = sum(categories.values())
    if total > 1.5:  # values given as percentages
        categories = {k: v / 100.0 for k, v in categories.items()}
    return categories


def _row_to_project(row: dict[str, Any]) -> Project:
    values: dict[str, Any] = {}
    for field in PROJECT_FIELDS:
        if field == "categories":
            continue
        raw = str(row.get(field, "") or "").strip()
        if raw == "":
            raise ValueError(f"missing value for '{field}'")
        if field in NUMERIC_FIELDS:
            try:
                number = float(raw)
            except ValueError as exc:
                raise ValueError(f"'{field}' is not numeric: {raw!r}") from exc
            if field in RATIO_FIELDS and 1.0 < number <= 100.0:
                number = number / 100.0  # percentage given instead of ratio
            values[field] = number
        else:
            values[field] = raw
    values["categories"] = _parse_categories(row)
    return Project(**values)


def import_projects_from_csv(
    csv_path: str | Path | None = None,
) -> tuple[list[Project], list[str]]:
    """Import projects from CSV.

    Returns ``(valid_projects, messages)`` where messages describe rows that were skipped.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame.columns = [normalize_header(col) for col in frame.columns]

    projects: list[Project] = []
    messages: list[str] = []
    for index, row in frame.iterrows():
        line_no = int(index) + 2  # header is line 1
        try:
            project = _row_to_project(row.to_dict())
        except (ValueError, KeyError, TypeError) as exc:
            messages.append(f"line {line_no}: {exc}")
            continue
        errors, _warnings = validate_project(project)
        if errors:
            messages.append(f"line {line_no} ({project.name}): " + "; ".join(errors))
            continue
        projects.append(project)
    return projects, messages
