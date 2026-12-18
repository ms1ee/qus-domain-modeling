"""Bulk CSV import of project records. Template: src/data/template.csv."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import (
    NUMERIC_RANGES,
    TEMPLATE_PATH,
    Project,
    parse_categories,
    parse_ratio,
)

FIELD_ALIASES: dict[str, list[str]] = {
    "name": ["store_name", "project_name", "store"],
    "city": [],
    "area": ["region", "district"],
    "business_circle_type": ["business_district_type", "circle_type", "business_circle"],
    "longitude": ["lng", "lon"],
    "latitude": ["lat"],
    "avg_item_price": ["average_item_price", "unit_price", "avg_price"],
    "daily_customers": ["daily_exposure", "daily_traffic"],
    "conversion_rate": ["in_store_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_ratio"],
    "packaging_cost_ratio": ["packaging_ratio"],
    "monthly_rent": ["rent"],
    "monthly_labor_cost": ["labor_cost", "labor"],
    "monthly_marketing_cost": ["marketing_cost", "marketing"],
    "commission_rate": ["commission"],
    "platform_fee_rate": ["platform_fee"],
    "initial_investment": ["investment"],
}

CATEGORY_PREFIXES = ("category_", "cat_")
TEXT_FIELDS = ("city", "area", "business_circle_type")


def _normalize_header(header: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _map_columns(columns: list[str]) -> tuple[dict[str, str], dict[str, str], str | None]:
    normalized = {_normalize_header(c): c for c in columns}
    mapping: dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in [field_name] + aliases:
            if alias in normalized:
                mapping[field_name] = normalized[alias]
                break
    category_cols: dict[str, str] = {}
    for norm, original in normalized.items():
        for prefix in CATEGORY_PREFIXES:
            if norm.startswith(prefix) and len(norm) > len(prefix):
                category_cols[norm[len(prefix):]] = original
    return mapping, category_cols, normalized.get("categories")


def _parse_number(raw: str, field_name: str) -> float:
    if raw == "":
        raise ValueError(f"missing value for {field_name}")
    try:
        return parse_ratio(raw) if raw.endswith("%") else float(raw)
    except ValueError as exc:
        raise ValueError(f"{field_name} is not numeric: {raw!r}") from exc


def _row_to_project(row: pd.Series, mapping: dict[str, str], category_cols: dict[str, str],
                    categories_col: str | None, index: int) -> Project:
    def cell(field_name: str) -> str:
        col = mapping.get(field_name)
        if col is None:
            return ""
        value = row[col]
        return "" if pd.isna(value) else str(value).strip()

    name = cell("name") or f"store_{index + 1}"
    values: dict[str, Any] = {"name": name}
    for field_name in TEXT_FIELDS:
        text = cell(field_name)
        if not text:
            raise ValueError(f"missing value for {field_name}")
        values[field_name] = text
    for field_name in NUMERIC_RANGES:
        values[field_name] = _parse_number(cell(field_name), field_name)

    categories: dict[str, float] = {}
    for cat_name, col in category_cols.items():
        raw = "" if pd.isna(row[col]) else str(row[col]).strip()
        if raw:
            ratio = _parse_number(raw, f"category_{cat_name}")
            if ratio > 0:
                categories[cat_name] = ratio
    if not categories and categories_col is not None:
        raw = "" if pd.isna(row[categories_col]) else str(row[categories_col]).strip()
        categories = parse_categories(raw)
    if not categories:
        raise ValueError("no menu category ratios found")

    return Project(categories=categories, **values)


def import_projects_from_csv(csv_path: str | Path | None = None) -> tuple[list[Project], list[str]]:
    """Import projects from CSV. Returns ``(projects, error_messages)``.

    Key metrics are extracted by column name (case and punctuation insensitive,
    with common aliases). Category shares come from ``category_<name>`` columns
    or a ``categories`` column with ``name:ratio;name:ratio`` text.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    mapping, category_cols, categories_col = _map_columns(list(df.columns))

    projects: list[Project] = []
    errors: list[str] = []
    for idx, row in df.iterrows():
        line_no = int(idx) + 2  # header is line 1
        try:
            projects.append(_row_to_project(row, mapping, category_cols, categories_col, int(idx)))
        except (ValueError, KeyError) as exc:
            errors.append(f"Row {line_no}: {exc}")
    return projects, errors
