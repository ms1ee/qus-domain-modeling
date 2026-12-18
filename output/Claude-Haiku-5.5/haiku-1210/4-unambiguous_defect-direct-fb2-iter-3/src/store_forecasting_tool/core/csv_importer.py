"""Bulk import of projects from CSV files based on src/data/template.csv."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .paths import TEMPLATE_CSV
from .project_models import Project

COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_customers", "daily_passenger_flow", "passenger_flow", "daily_traffic"),
    "conversion_rate": ("conversion_rate",),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "monthly_marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

REQUIRED_FIELDS = ("avg_item_price", "daily_customers", "conversion_rate")

DEFAULT_NUMBERS: dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.03,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.15,
    "platform_fee_rate": 0.03,
    "initial_investment": 0.0,
}

DEFAULT_TEXT: dict[str, str] = {
    "city": "",
    "area": "",
    "business_circle_type": "mixed",
}

CATEGORY_PREFIXES = ("category_", "cat_")


def _normalise_header(header: Any) -> str:
    text = str(header).replace("\ufeff", "").strip().lower()
    return re.sub(r"[\s\-]+", "_", text)


def _parse_number(text: Any, label: str) -> float:
    raw = str(text).strip().replace(",", "")
    if not raw:
        raise ValueError(f"{label} is empty")
    percent = raw.endswith("%")
    if percent:
        raw = raw[:-1].strip()
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{label} is not numeric: {text!r}") from exc
    return value / 100.0 if percent else value


def _parse_categories(text: str) -> dict[str, float]:
    text = text.strip()
    if not text:
        return {}
    if text.startswith("{"):
        data = json.loads(text)
        return {str(k).strip(): _parse_number(v, "category ratio") for k, v in data.items()}
    result: dict[str, float] = {}
    for part in re.split(r"[;,]", text):
        part = part.strip()
        if not part:
            continue
        separator = ":" if ":" in part else "="
        name, _, value = part.partition(separator)
        result[name.strip()] = _parse_number(value, f"category '{name.strip()}' ratio")
    return result


def _map_columns(headers: list[str]) -> tuple[dict[str, str], dict[str, str], str | None]:
    normalised = {_normalise_header(h): h for h in headers}
    mapping: dict[str, str] = {}
    for field_name, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in normalised:
                mapping[field_name] = normalised[alias]
                break
    category_columns: dict[str, str] = {}
    for norm, original in normalised.items():
        for prefix in CATEGORY_PREFIXES:
            if norm.startswith(prefix) and len(norm) > len(prefix):
                category_columns[norm[len(prefix):]] = original
                break
    categories_column = normalised.get("categories")
    return mapping, category_columns, categories_column


def _row_to_project(
    row: dict[str, Any],
    mapping: dict[str, str],
    category_columns: dict[str, str],
    categories_column: str | None,
    index: int,
) -> Project:
    def cell(field_name: str) -> str:
        column = mapping.get(field_name)
        if column is None:
            return ""
        return str(row.get(column, "")).strip()

    kwargs: dict[str, Any] = {}
    for field_name, default in DEFAULT_TEXT.items():
        kwargs[field_name] = cell(field_name) or default
    for field_name, default in DEFAULT_NUMBERS.items():
        text = cell(field_name)
        kwargs[field_name] = _parse_number(text, field_name) if text else default
    for field_name in REQUIRED_FIELDS:
        kwargs[field_name] = _parse_number(cell(field_name), field_name)

    categories: dict[str, float] = {}
    for category_name, column in category_columns.items():
        text = str(row.get(column, "")).strip()
        if text:
            categories[category_name] = _parse_number(text, f"category '{category_name}'")
    if categories_column is not None:
        categories.update(_parse_categories(str(row.get(categories_column, ""))))
    if not categories:
        raise ValueError("no category proportions found")

    name = cell("name")
    if not name:
        city = kwargs["city"] or "store"
        area = kwargs["area"] or "site"
        name = f"{city}_{area}_{index:03d}"

    kwargs["name"] = name
    kwargs["categories"] = categories
    return Project(**kwargs)


def _unique_name(name: str, used: set[str]) -> str:
    candidate = name
    suffix = 2
    while candidate in used:
        candidate = f"{name}_{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def import_projects_from_csv(path: str | Path | None = None) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Returns (projects, errors) where errors describes rows that were skipped.
    Defaults to the template file src/data/template.csv.
    """
    csv_path = Path(path) if path else TEMPLATE_CSV
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    mapping, category_columns, categories_column = _map_columns(list(frame.columns))

    missing = [field_name for field_name in REQUIRED_FIELDS if field_name not in mapping]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    projects: list[Project] = []
    errors: list[str] = []
    used_names: set[str] = set()
    for index, row in enumerate(frame.to_dict("records"), start=1):
        try:
            project = _row_to_project(row, mapping, category_columns, categories_column, index)
        except (ValueError, json.JSONDecodeError) as exc:
            errors.append(f"Row {index}: {exc}")
            continue
        project.name = _unique_name(project.name, used_names)
        projects.append(project)
    return projects, errors


def extract_key_metrics(project: Project) -> dict[str, float]:
    """Key metrics automatically extracted from an imported project."""
    return {
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "monthly_fixed_cost": project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
        "category_count": float(len(project.categories)),
    }
