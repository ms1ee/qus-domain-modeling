"""Bulk CSV import of store projects using src/data/template.csv as the template.

Column matching is case-insensitive and ignores spaces and hyphens. Each column
is matched by its Project field name (e.g. ``avg_item_price``) or by one of the
aliases listed in FIELD_ALIASES. Category composition can be given either as a
single ``categories`` column (``Hot Dishes:0.5;Drinks:0.3;Desserts:0.2``) or as
one ``category_<name>`` column per category. Rates may be written as fractions
(0.3) or percentages (30%).
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

from .project_models import CONSTRUCTOR_FIELDS, NUMERIC_FIELDS, Project

TEMPLATE_PATH: Path = Path(__file__).resolve().parents[2] / "data" / "template.csv"

CATEGORY_COLUMN_PREFIX = "category_"

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("store_name", "project_name", "project"),
    "city": ("city_name",),
    "area": ("region", "district", "area_name"),
    "business_circle_type": ("business_district_type", "district_type", "business_circle", "circle_type"),
    "longitude": ("lng", "lon", "long"),
    "latitude": ("lat",),
    "categories": ("category_composition", "category_proportions"),
    "avg_item_price": ("average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customer_flow", "daily_traffic", "daily_passenger_flow"),
    "conversion_rate": ("in_store_conversion_rate", "conversion"),
    "ingredient_cost_ratio": ("ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_ratio",),
    "monthly_rent": ("rent", "rent_monthly"),
    "monthly_labor_cost": ("labor_cost", "monthly_labor", "labor"),
    "monthly_marketing_cost": ("marketing_cost", "marketing", "monthly_marketing"),
    "commission_rate": ("platform_commission_rate", "commission"),
    "platform_fee_rate": ("delivery_fee_rate", "platform_fee"),
    "initial_investment": ("investment", "capex"),
}


def parse_number(text: str, field: str = "value") -> float:
    """Parse a number; a trailing % divides by 100. Thousands separators are ignored."""
    cleaned = str(text).strip().replace(",", "").replace(" ", "")
    if not cleaned:
        raise ValueError(f"{field} is empty")
    is_percent = cleaned.endswith("%")
    if is_percent:
        cleaned = cleaned[:-1]
    try:
        value = float(cleaned)
    except ValueError:
        raise ValueError(f"{field} is not a number: {text!r}") from None
    return value / 100.0 if is_percent else value


def _normalise_category_ratios(categories: dict[str, float]) -> dict[str, float]:
    total = sum(categories.values())
    if total > 1.5:
        return {name: value / 100.0 for name, value in categories.items()}
    return categories


def parse_categories(text: str) -> dict[str, float]:
    """Parse category composition text such as 'Hot Dishes:0.5;Drinks:0.3'.

    Accepts separators ';', '|' or ','; name/ratio separators ':' or '='.
    A JSON object string is also accepted. Empty text returns an empty dict.
    """
    raw = str(text or "").strip()
    if not raw:
        return {}
    if raw.startswith("{"):
        data = json.loads(raw)
        parsed = {str(key).strip(): parse_number(str(value), str(key)) for key, value in data.items()}
        return _normalise_category_ratios(parsed)
    result: dict[str, float] = {}
    for item in re.split(r"[;|,]", raw):
        item = item.strip()
        if not item:
            continue
        parts = re.split(r"[:=]", item, maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"Invalid category entry {item!r}; use 'Name:ratio'")
        name = parts[0].strip()
        if not name:
            raise ValueError(f"Category name is empty in {item!r}")
        result[name] = parse_number(parts[1], name)
    return _normalise_category_ratios(result)


def _normalise_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", header.strip().lower())


def _map_columns(headers: list[str]) -> dict[str, str]:
    """Map canonical field names to the original CSV header names."""
    normalised = {_normalise_header(header): header for header in headers if header}
    mapping: dict[str, str] = {}
    for canonical in CONSTRUCTOR_FIELDS:
        candidates = (canonical, *FIELD_ALIASES.get(canonical, ()))
        for candidate in candidates:
            if candidate in normalised:
                mapping[canonical] = normalised[candidate]
                break
    return mapping


def _row_to_project(
    cells: dict[str, str], mapping: dict[str, str], category_columns: list[str]
) -> Project:
    def text(field: str) -> str:
        header = mapping.get(field)
        return cells.get(header, "") if header else ""

    def number(field: str) -> float:
        raw = text(field)
        if not raw:
            raise ValueError(f"'{field}' is empty")
        return parse_number(raw, field)

    name = text("name")
    if not name:
        raise ValueError("'name' is empty")

    categories: dict[str, float] = {}
    if "categories" in mapping:
        categories.update(parse_categories(text("categories")))
    for header in category_columns:
        raw = cells.get(header, "")
        if not raw:
            continue
        category_name = header.strip()[len(CATEGORY_COLUMN_PREFIX):].strip()
        if not category_name:
            raise ValueError(f"Column '{header}' has no category name")
        categories[category_name] = parse_number(raw, header)
    categories = _normalise_category_ratios(categories)
    if not categories:
        raise ValueError("no category composition provided")

    kwargs: dict[str, Any] = {
        "name": name,
        "city": text("city"),
        "area": text("area"),
        "business_circle_type": text("business_circle_type"),
        "categories": categories,
    }
    for field in NUMERIC_FIELDS:
        kwargs[field] = number(field)
    return Project(**kwargs)


def import_projects_from_csv(csv_path: str | Path) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Returns (projects, row_errors). Rows with errors are skipped and described
    in row_errors with their line numbers. Blank rows are ignored.
    """
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")

    projects: list[Project] = []
    row_errors: list[str] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = [header for header in (reader.fieldnames or []) if header is not None]
        if not headers:
            raise ValueError("CSV file has no header row")
        mapping = _map_columns(headers)
        if "name" not in mapping:
            raise ValueError("CSV must contain a 'name' column")
        category_columns = [
            header for header in headers
            if _normalise_header(header).startswith(CATEGORY_COLUMN_PREFIX)
        ]
        for row_number, row in enumerate(reader, start=2):
            cells = {key: (value or "").strip() for key, value in row.items() if key is not None}
            if not any(cells.values()):
                continue
            try:
                projects.append(_row_to_project(cells, mapping, category_columns))
            except ValueError as exc:
                row_errors.append(f"Row {row_number}: {exc}")
    return projects, row_errors


def extract_key_metrics(project: Project) -> dict[str, Any]:
    """Extract key metrics from an imported project for quick review."""
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    return {
        "store": project.name,
        "avg_item_price": round(project.avg_item_price, 2),
        "daily_customers": round(project.daily_customers, 2),
        "conversion_rate": round(project.conversion_rate, 4),
        "estimated_monthly_revenue": round(project.rough_monthly_revenue(), 2),
        "monthly_fixed_costs": round(
            project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost, 2
        ),
        "variable_cost_ratio": round(variable_ratio, 4),
        "category_count": len(project.categories),
    }
