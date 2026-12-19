"""Bulk import of projects from CSV using src/data/template.csv as the template.

Column matching is case-insensitive and ignores spaces, hyphens and surrounding
whitespace. Each Project field may be given under its own name or one of its
aliases. Category proportions may be given as columns named
'category_<name>' (e.g. category_main_dishes) or as a single 'categories'
column containing a JSON object or 'name:ratio' pairs separated by ';'.
Ratio fields accept fractions (0.3) or percentages (30 or 30%).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

TEXT_FIELDS = {"name", "city", "area", "business_circle_type"}
RATIO_FIELDS = {
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate", "platform_subsidy_rate",
}
NUMERIC_FIELDS = {
    "longitude", "latitude", "avg_item_price", "daily_customers",
    "monthly_rent", "monthly_labor_cost", "monthly_marketing_cost",
    "initial_investment", "price_elasticity", "category_influence",
}

ALIASES: dict[str, list[str]] = {
    "name": ["store_name", "project_name", "store"],
    "area": ["region", "district"],
    "business_circle_type": ["business_district_type", "business_district", "circle_type"],
    "longitude": ["lng", "lon"],
    "latitude": ["lat"],
    "avg_item_price": ["average_price", "unit_price", "customer_unit_price"],
    "daily_customers": ["daily_traffic", "daily_customer_flow"],
    "conversion_rate": ["in_store_conversion_rate", "in_store_conversion"],
    "ingredient_cost_ratio": ["ingredient_ratio"],
    "packaging_cost_ratio": ["packaging_ratio"],
    "monthly_rent": ["rent"],
    "monthly_labor_cost": ["labor_cost", "labor"],
    "monthly_marketing_cost": ["marketing_cost", "marketing"],
    "commission_rate": ["commission"],
    "platform_fee_rate": ["platform_fee"],
    "initial_investment": ["investment"],
    "platform_subsidy_rate": ["subsidy_rate"],
    "price_elasticity": ["elasticity"],
    "category_influence": ["category_influence_factor"],
}

_PROJECT_FIELDS = set(Project.__dataclass_fields__.keys())


def _normalize_header(header: Any) -> str:
    text = str(header).strip().lower()
    text = re.sub(r"[\s\-]+", "_", text)
    return text


def _build_header_map(columns: list[str]) -> dict[str, str]:
    alias_to_field: dict[str, str] = {}
    for field_name in _PROJECT_FIELDS:
        if field_name == "categories":
            continue
        alias_to_field[field_name] = field_name
    for field_name, aliases in ALIASES.items():
        for alias in aliases:
            alias_to_field[alias] = field_name
    mapping: dict[str, str] = {}
    for col in columns:
        norm = _normalize_header(col)
        if norm in alias_to_field:
            mapping[col] = alias_to_field[norm]
    return mapping


def _parse_number(raw: str, is_ratio: bool) -> float:
    text = raw.strip()
    has_percent = text.endswith("%")
    cleaned = text.replace("%", "").replace(",", "")
    value = float(cleaned)
    if is_ratio and (has_percent or value > 1.0):
        value /= 100.0
    return value


def _parse_categories(raw: str) -> dict[str, float]:
    text = raw.strip()
    if not text:
        return {}
    if text.startswith("{"):
        data = json.loads(text)
        return {str(k): _parse_number(str(v), True) for k, v in data.items()}
    result: dict[str, float] = {}
    for part in text.split(";"):
        if not part.strip():
            continue
        name, _, value = part.partition(":")
        if not value:
            raise ValueError(f"invalid category entry '{part}'; expected name:ratio")
        result[name.strip()] = _parse_number(value, True)
    return result


def _row_to_project(row: dict[str, Any], header_map: dict[str, str]) -> Project | None:
    kwargs: dict[str, Any] = {}
    categories: dict[str, float] = {}

    for col, value in row.items():
        if value is None:
            continue
        raw = str(value).strip()
        if raw == "" or raw.lower() == "nan":
            continue
        norm = _normalize_header(col)

        if col in header_map:
            field_name = header_map[col]
            if field_name in TEXT_FIELDS:
                kwargs[field_name] = raw
            elif field_name in RATIO_FIELDS:
                kwargs[field_name] = _parse_number(raw, True)
            elif field_name in NUMERIC_FIELDS:
                kwargs[field_name] = _parse_number(raw, False)
            continue

        if norm == "categories":
            categories.update(_parse_categories(raw))
        elif norm.startswith("category_"):
            cat_name = norm[len("category_"):]
            if cat_name:
                categories[cat_name] = _parse_number(raw, True)

    if not kwargs.get("name") and not categories and not kwargs:
        return None
    if categories:
        kwargs["categories"] = categories
    return Project.from_dict(kwargs)


def import_projects_from_csv(csv_path: str | Path | None = None) -> tuple[list[Project], list[str]]:
    """Import projects from CSV.

    Returns (projects, errors). Rows that cannot be parsed are reported in errors
    with their line numbers and skipped.
    """
    path = Path(csv_path) if csv_path is not None else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    df = pd.read_csv(path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    header_map = _build_header_map(list(df.columns))

    projects: list[Project] = []
    errors: list[str] = []
    for idx, row in enumerate(df.to_dict(orient="records"), start=2):
        try:
            project = _row_to_project(row, header_map)
        except (ValueError, json.JSONDecodeError) as exc:
            errors.append(f"line {idx}: {exc}")
            continue
        if project is None:
            continue
        if not project.name or project.name == "Untitled Store":
            project.name = f"imported_store_{idx}"
        projects.append(project)
    return projects, errors
