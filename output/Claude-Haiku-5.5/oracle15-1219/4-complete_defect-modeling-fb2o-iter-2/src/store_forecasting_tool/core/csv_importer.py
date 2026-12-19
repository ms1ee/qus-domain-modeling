"""Bulk import of projects from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Optional, Union

from .paths import TEMPLATE_CSV_PATH
from .project_models import NUMERIC_FIELDS, Project
from .validation import validate_project

RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("store_name", "project_name", "store"),
    "city": (),
    "area": ("region",),
    "business_circle_type": ("business_district_type", "business_circle", "district_type"),
    "longitude": ("lng", "lon"),
    "latitude": ("lat",),
    "avg_item_price": ("average_item_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_traffic", "daily_customer_flow", "daily_customer"),
    "conversion_rate": ("order_conversion_rate",),
    "ingredient_cost_ratio": ("ingredient_ratio",),
    "packaging_cost_ratio": ("packaging_ratio",),
    "monthly_rent": ("rent",),
    "monthly_labor_cost": ("labor_cost", "labor"),
    "monthly_marketing_cost": ("marketing_cost", "marketing"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee",),
    "initial_investment": ("investment",),
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


def _normalize_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", header.strip().lower())


def _build_column_map(headers: list[str]) -> dict[str, str]:
    normalized = {_normalize_header(header): header for header in headers}
    mapping: dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for candidate in (field_name, *aliases):
            if candidate in normalized:
                mapping[field_name] = normalized[candidate]
                break
    return mapping


def _parse_number(text: str, field_name: str) -> float:
    cleaned = text.strip().replace(",", "")
    had_percent = "%" in cleaned
    cleaned = cleaned.replace("%", "")
    value = float(cleaned)
    if field_name in RATIO_FIELDS and (had_percent or value > 1.0):
        value /= 100.0
    return value


def _parse_categories(row: dict, headers: list[str], column_map: dict[str, str]) -> dict[str, float]:
    categories: dict[str, float] = {}
    raw = (row.get(column_map.get("categories", ""), "") or "") if "categories" in column_map else ""
    for item in re.split(r"[;|,]", raw):
        if not item.strip():
            continue
        parts = re.split(r"[:=]", item, maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"Invalid category entry '{item}'")
        value = _parse_number(parts[1], "category")
        categories[parts[0].strip()] = value
    for header in headers:
        normalized = _normalize_header(header)
        if normalized.startswith("category_"):
            text = (row.get(header) or "").strip()
            if text:
                categories[header.strip()[len("category_"):]] = _parse_number(text, "category")
    return categories


def _row_to_project(row: dict, headers: list[str], column_map: dict[str, str]) -> Project:
    def get_text(field_name: str) -> str:
        column = column_map.get(field_name)
        if column is None:
            return ""
        return (row.get(column) or "").strip()

    name = get_text("name")
    if not name:
        raise ValueError("missing store name")

    kwargs: dict = {field: get_text(field) for field in TEXT_FIELDS}
    for field_name in NUMERIC_FIELDS:
        text = get_text(field_name)
        kwargs[field_name] = _parse_number(text, field_name) if text else 0.0
    kwargs["categories"] = _parse_categories(row, headers, column_map)
    return Project(**kwargs)


def import_projects_from_csv(csv_path: Union[str, Path] = TEMPLATE_CSV_PATH) -> list[Project]:
    """Import projects from a CSV file.

    Key metrics are extracted by column name (aliases are accepted). Rows that
    cannot be parsed or fail validation are skipped and reported on stdout.
    """
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")

    text: Optional[str] = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            text = path.read_text(encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError(f"Cannot decode CSV file: {path}")

    reader = csv.DictReader(text.splitlines())
    headers = list(reader.fieldnames or [])
    if not headers:
        raise ValueError("CSV file has no header row")
    column_map = _build_column_map(headers)

    projects: list[Project] = []
    for line_no, row in enumerate(reader, start=2):
        try:
            project = _row_to_project(row, headers, column_map)
        except (ValueError, TypeError) as exc:
            print(f"[CSV] Row {line_no} skipped: {exc}")
            continue
        errors, warnings = validate_project(project)
        for warning in warnings:
            print(f"[CSV] Row {line_no} ({project.name}) warning: {warning}")
        if errors:
            print(f"[CSV] Row {line_no} ({project.name}) skipped: {'; '.join(errors)}")
            continue
        projects.append(project)
    return projects
