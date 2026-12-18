"""Bulk CSV import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, List

from .project_models import PROJECT_FIELDS, STRING_PROJECT_FIELDS, Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

NUMERIC_FIELDS = tuple(
    field for field in PROJECT_FIELDS if field not in STRING_PROJECT_FIELDS + ("categories",)
)
REQUIRED_COLUMNS = STRING_PROJECT_FIELDS + NUMERIC_FIELDS

# Common alternative column names accepted during import.
COLUMN_ALIASES = {
    "store_name": "name",
    "store": "name",
    "region": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "business_circle": "business_circle_type",
    "lat": "latitude",
    "lng": "longitude",
    "lon": "longitude",
    "price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "customers": "daily_customers",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
}


def _normalize_header(header: str) -> str:
    key = str(header).strip().lower().replace(" ", "_").replace("-", "_")
    return COLUMN_ALIASES.get(key, key)


def _parse_categories(row: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    raw = row.get("categories", "")
    if raw:
        for part in raw.split(";"):
            part = part.strip()
            if not part:
                continue
            if ":" not in part:
                raise ValueError(f"invalid category entry '{part}', expected name:ratio")
            name, value = part.rsplit(":", 1)
            categories[name.strip()] = float(value)
    for key, value in row.items():
        if key.startswith("category_") and value:
            categories[key[len("category_"):]] = float(value)
    if not categories:
        return {"General": 1.0}
    total = sum(categories.values())
    if total > 1.5:  # values were supplied as percentages
        categories = {name: value / 100.0 for name, value in categories.items()}
    return categories


def _row_to_kwargs(row: Dict[str, str]) -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {}
    for field in STRING_PROJECT_FIELDS:
        if not row.get(field):
            raise ValueError(f"column '{field}' is empty")
        kwargs[field] = row[field]
    for field in NUMERIC_FIELDS:
        raw = row.get(field, "")
        if raw == "":
            raise ValueError(f"column '{field}' is empty")
        value = float(raw)
        if (field.endswith("_rate") or field.endswith("_ratio")) and value > 1.0:
            value = value / 100.0  # accept percentage notation such as 30 for 30%
        kwargs[field] = value
    kwargs["categories"] = _parse_categories(row)
    return kwargs


def import_projects_from_csv(csv_path: str | Path | None = None) -> List[Project]:
    """Import projects from a CSV file; defaults to the bundled template path.

    Each data row becomes one Project. Key metrics are extracted from the
    columns that match Project attributes (see template.csv). Category
    proportions can be given either as a ``categories`` column using
    ``name:ratio;name:ratio`` or as ``category_<name>`` columns.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")

    projects: List[Project] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row.")
        headers = [_normalize_header(header) for header in reader.fieldnames]
        reader.fieldnames = headers
        missing = [column for column in REQUIRED_COLUMNS if column not in headers]
        if missing:
            raise ValueError(f"CSV is missing required column(s): {', '.join(missing)}")

        for line_no, raw_row in enumerate(reader, start=2):
            row = {
                key: value.strip() if isinstance(value, str) else ""
                for key, value in raw_row.items()
                if key is not None
            }
            if not any(row.values()):
                continue
            try:
                kwargs = _row_to_kwargs(row)
            except ValueError as exc:
                raise ValueError(f"Row {line_no}: {exc}") from exc
            projects.append(Project(**kwargs))

    if not projects:
        raise ValueError("CSV file contains no data rows.")
    return projects
