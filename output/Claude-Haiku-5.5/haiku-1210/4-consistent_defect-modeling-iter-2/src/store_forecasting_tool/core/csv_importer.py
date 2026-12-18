"""Bulk CSV import of store projects. The template is src/data/template.csv.

Column matching is case-insensitive and tolerant of spaces/hyphens. Each Project
field may be given under its own name or a known alias. Category proportions can
be given as a 'categories' column (e.g. 'hotpot:0.6;drink:0.4') and/or as one
column per category named 'category_<name>' (e.g. 'category_hotpot' = 0.6).
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

from .project_models import (
    NUMERIC_FIELDS,
    PROJECT_FIELDS,
    TEMPLATE_PATH,
    Project,
    _to_float,
    parse_category_text,
)

OPTIONAL_DEFAULTS: Dict[str, float] = {
    "packaging_cost_ratio": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
}

REQUIRED_FIELDS: Tuple[str, ...] = tuple(
    f for f in PROJECT_FIELDS if f not in OPTIONAL_DEFAULTS and f != "categories"
)

COLUMN_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("store_name", "store"),
    "area": ("region", "district", "area_name"),
    "business_circle_type": ("business_district_type", "business_circle", "district_type"),
    "longitude": ("lng", "lon"),
    "latitude": ("lat",),
    "avg_item_price": ("average_item_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_customer_flow", "daily_traffic", "passenger_flow"),
    "conversion_rate": ("order_conversion_rate",),
    "ingredient_cost_ratio": ("ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_ratio",),
    "monthly_rent": ("rent",),
    "monthly_labor_cost": ("labor_cost", "labor"),
    "monthly_marketing_cost": ("marketing_cost", "marketing"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee",),
    "initial_investment": ("investment",),
}


def _normalise_header(header: str) -> str:
    return header.strip().lower().replace(" ", "_").replace("-", "_")


def read_template_columns(path: Union[str, Path] = TEMPLATE_PATH) -> List[str]:
    """Return the column names declared in the import template."""
    with open(path, newline="", encoding="utf-8-sig") as handle:
        header = next(csv.reader(handle), [])
    return [column.strip() for column in header]


def _build_column_map(headers: Sequence[str]) -> Tuple[Dict[str, int], List[Tuple[str, int]]]:
    normalised: Dict[str, int] = {}
    for index, header in enumerate(headers):
        normalised.setdefault(_normalise_header(header), index)

    column_map: Dict[str, int] = {}
    for field_name in PROJECT_FIELDS:
        for candidate in (field_name, *COLUMN_ALIASES.get(field_name, ())):
            if candidate in normalised:
                column_map[field_name] = normalised[candidate]
                break

    category_columns: List[Tuple[str, int]] = []
    prefix = "category_"
    for index, header in enumerate(headers):
        key = _normalise_header(header)
        if key.startswith(prefix) and len(key) > len(prefix):
            category_columns.append((header.strip()[len(prefix):].strip(), index))
    return column_map, category_columns


def _cell(row: Sequence[str], index: Optional[int]) -> Optional[str]:
    if index is None or index >= len(row):
        return None
    value = row[index].strip()
    return value or None


def _row_to_project(
    row: Sequence[str],
    column_map: Dict[str, int],
    category_columns: List[Tuple[str, int]],
) -> Project:
    kwargs: Dict[str, object] = {}
    for field_name in PROJECT_FIELDS:
        if field_name == "categories":
            continue
        raw = _cell(row, column_map.get(field_name))
        if raw is None:
            if field_name in OPTIONAL_DEFAULTS:
                kwargs[field_name] = OPTIONAL_DEFAULTS[field_name]
                continue
            raise ValueError(f"missing value for '{field_name}'")
        if field_name in NUMERIC_FIELDS:
            kwargs[field_name] = _to_float(raw, field_name)
        else:
            kwargs[field_name] = raw

    categories = parse_category_text(_cell(row, column_map.get("categories")))
    for category_name, index in category_columns:
        raw = _cell(row, index)
        if raw is not None:
            categories.update(parse_category_text(f"{category_name}:{raw}"))
    if not categories:
        raise ValueError("no category proportions given")
    kwargs["categories"] = categories
    return Project(**kwargs)  # type: ignore[arg-type]


def import_projects_from_csv(path: Union[str, Path]) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns (projects, errors). Rows that cannot be parsed are reported in errors
    and skipped; the remaining rows are returned as Project objects.
    """
    projects: List[Project] = []
    errors: List[str] = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        headers = next(reader, None)
        if headers is None:
            return [], ["the CSV file is empty"]

        column_map, category_columns = _build_column_map(headers)
        missing = [f for f in REQUIRED_FIELDS if f not in column_map]
        if missing:
            return [], [f"missing required columns: {', '.join(missing)}"]

        for row_number, row in enumerate(reader, start=2):
            if not any(cell.strip() for cell in row):
                continue
            try:
                projects.append(_row_to_project(row, column_map, category_columns))
            except ValueError as exc:
                errors.append(f"row {row_number}: {exc}")
    return projects, errors
