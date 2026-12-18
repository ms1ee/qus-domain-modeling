"""Bulk import of store projects from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from ..paths import TEMPLATE_CSV
from .project_models import (
    FORECAST_SETTING_FIELDS,
    NUMERIC_INPUT_FIELDS,
    RATIO_FIELDS,
    Project,
)

# Accepted header names (normalized to lower-case with underscores) per field.
FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["store_name", "project_name", "store"],
    "city": ["city_name"],
    "area": ["region", "district", "area_name"],
    "business_circle_type": ["business_district_type", "district_type", "business_type", "circle_type"],
    "longitude": ["lng", "lon", "long"],
    "latitude": ["lat"],
    "avg_item_price": ["average_item_price", "unit_price", "avg_price", "item_price"],
    "daily_customers": ["daily_customer", "daily_traffic", "traffic"],
    "conversion_rate": ["in_store_conversion_rate", "conversion"],
    "ingredient_cost_ratio": ["ingredient_ratio", "ingredient_cost"],
    "packaging_cost_ratio": ["packaging_ratio", "packaging_cost"],
    "monthly_rent": ["rent", "rent_monthly"],
    "monthly_labor_cost": ["labor_cost", "labor", "monthly_labor"],
    "monthly_marketing_cost": ["marketing_cost", "marketing", "monthly_marketing"],
    "commission_rate": ["commission"],
    "platform_fee_rate": ["platform_fee"],
    "initial_investment": ["investment", "capital"],
    "subsidy_rate": ["platform_subsidy_rate", "subsidy"],
    "price_elasticity": ["price_elasticity_coefficient", "elasticity"],
    "category_influence": ["category_influence_factor"],
}

REQUIRED_NUMERIC_FIELDS = tuple(
    f for f in NUMERIC_INPUT_FIELDS
)  # every core numeric input must be present


def _normalize_header(header: str) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _build_field_columns(columns: List[str]) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Map Project fields to CSV headers, and category names to CSV headers."""
    normalized = {_normalize_header(c): c for c in columns}
    field_map: Dict[str, str] = {}
    for field, aliases in FIELD_ALIASES.items():
        for candidate in [field] + aliases:
            if candidate in normalized:
                field_map[field] = normalized[candidate]
                break
    for field in ("name", "city", "area", "business_circle_type"):
        if field not in field_map:
            for candidate in [field]:
                if candidate in normalized:
                    field_map[field] = normalized[candidate]
    for field in NUMERIC_INPUT_FIELDS + FORECAST_SETTING_FIELDS:
        if field not in field_map and field in normalized:
            field_map[field] = normalized[field]

    category_map: Dict[str, str] = {}
    mapped_headers = set(field_map.values())
    for norm, original in normalized.items():
        if original in mapped_headers:
            continue
        for prefix in ("category_", "cat_"):
            if norm.startswith(prefix):
                cat_name = original.strip()[len(prefix):] or original
                category_map[cat_name.strip().replace("_", " ").title()] = original
                break
    return field_map, category_map


def _parse_number(raw: object, field: str) -> float:
    text = str(raw).strip()
    if text == "" or text.lower() in ("nan", "none", "null"):
        raise ValueError(f"missing value for '{field}'")
    had_percent = "%" in text
    cleaned = text.replace("%", "").replace(",", "")
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"'{field}' is not a number: {text!r}") from exc
    if had_percent:
        value /= 100.0
    elif field in RATIO_FIELDS and value > 1.0:
        value /= 100.0
    return value


def _optional_text(row: pd.Series, field_map: Dict[str, str], field: str, default: str = "") -> str:
    column = field_map.get(field)
    if column is None:
        return default
    value = row.get(column, default)
    text = "" if value is None else str(value).strip()
    return text if text and text.lower() != "nan" else default


def _row_to_project(row: pd.Series, index: int, field_map: Dict[str, str],
                    category_map: Dict[str, str]) -> Project:
    values: Dict[str, float] = {}
    for field in REQUIRED_NUMERIC_FIELDS:
        column = field_map.get(field)
        if column is None:
            raise ValueError(f"column for '{field}' not found in CSV header")
        values[field] = _parse_number(row[column], field)

    categories: Dict[str, float] = {}
    for cat_name, column in category_map.items():
        raw = str(row[column]).strip()
        if raw == "" or raw.lower() == "nan":
            continue
        categories[cat_name] = _parse_number(raw, cat_name)
    if not categories:
        raise ValueError("no category proportions found")

    name = _optional_text(row, field_map, "name", f"Store_{index + 1}")
    project = Project(
        name=name,
        city=_optional_text(row, field_map, "city"),
        area=_optional_text(row, field_map, "area"),
        business_circle_type=_optional_text(row, field_map, "business_circle_type", "mixed"),
        longitude=values["longitude"],
        latitude=values["latitude"],
        categories=categories,
        avg_item_price=values["avg_item_price"],
        daily_customers=values["daily_customers"],
        conversion_rate=values["conversion_rate"],
        ingredient_cost_ratio=values["ingredient_cost_ratio"],
        packaging_cost_ratio=values["packaging_cost_ratio"],
        monthly_rent=values["monthly_rent"],
        monthly_labor_cost=values["monthly_labor_cost"],
        monthly_marketing_cost=values["monthly_marketing_cost"],
        commission_rate=values["commission_rate"],
        platform_fee_rate=values["platform_fee_rate"],
        initial_investment=values["initial_investment"],
    )
    for field in FORECAST_SETTING_FIELDS:
        if field in field_map:
            raw = row[field_map[field]]
            if str(raw).strip() not in ("", "nan"):
                setattr(project, field, _parse_number(raw, field))
    return project


def import_projects_from_csv(csv_path: Optional[Path] = None) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns (projects, warnings). Rows that cannot be parsed or fail validation
    are skipped and reported in the warnings list.
    """
    source = Path(csv_path) if csv_path else TEMPLATE_CSV
    if not source.exists():
        raise FileNotFoundError(f"CSV file not found: {source}")

    frame = pd.read_csv(source, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    field_map, category_map = _build_field_columns(list(frame.columns))

    projects: List[Project] = []
    warnings: List[str] = []
    for index, (_, row) in enumerate(frame.iterrows()):
        line_no = index + 2  # header is line 1
        try:
            project = _row_to_project(row, index, field_map, category_map)
        except ValueError as exc:
            warnings.append(f"Row {line_no} skipped: {exc}.")
            continue
        errors = project.validate()
        if errors:
            warnings.append(f"Row {line_no} skipped: " + "; ".join(errors))
            continue
        warnings.extend(f"Row {line_no} ({project.name}): {w}" for w in project.consistency_warnings())
        projects.append(project)
    return projects, warnings
