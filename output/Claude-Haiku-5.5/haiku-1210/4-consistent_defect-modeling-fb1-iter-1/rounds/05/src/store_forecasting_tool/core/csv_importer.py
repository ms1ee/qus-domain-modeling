"""Bulk import of store projects from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import re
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

# Accepted header names (normalized) per field.
FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["store_name", "project_name", "store", "shop_name"],
    "city": ["city_name"],
    "area": ["region", "district", "area_name", "region_name"],
    "business_circle_type": ["business_district_type", "district_type", "business_type",
                             "circle_type", "business_circle", "business_district"],
    "longitude": ["lng", "lon", "long", "longitude_deg"],
    "latitude": ["lat", "latitude_deg"],
    "avg_item_price": ["average_item_price", "unit_price", "avg_price", "item_price",
                       "average_price", "price"],
    "daily_customers": ["daily_customer", "daily_traffic", "traffic", "daily_passenger_flow",
                        "passenger_flow"],
    "conversion_rate": ["in_store_conversion_rate", "conversion", "instore_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_ratio", "ingredient_cost", "ingredients_ratio",
                              "ingredient_cost_rate"],
    "packaging_cost_ratio": ["packaging_ratio", "packaging_cost", "packaging_cost_rate"],
    "monthly_rent": ["rent", "rent_monthly", "monthly_rent_cost"],
    "monthly_labor_cost": ["labor_cost", "labor", "monthly_labor", "personnel_cost",
                           "core_labor_cost", "salary_cost"],
    "monthly_marketing_cost": ["marketing_cost", "marketing", "monthly_marketing",
                               "promotion_cost", "promotional_cost"],
    "commission_rate": ["commission"],
    "platform_fee_rate": ["platform_fee", "delivery_platform_fee"],
    "initial_investment": ["investment", "capital", "total_investment"],
    "subsidy_rate": ["platform_subsidy_rate", "subsidy"],
    "price_elasticity": ["price_elasticity_coefficient", "elasticity"],
    "category_influence": ["category_influence_factor"],
}

REQUIRED_NUMERIC_FIELDS = tuple(NUMERIC_INPUT_FIELDS)
_NUMBER_PATTERN = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def _normalize_header(header: str) -> str:
    """Lower-case, drop bracketed units, and turn punctuation/spaces into underscores."""
    text = str(header).strip().lower()
    text = re.sub(r"\(.*?\)|\[.*?\]|\{.*?\}", " ", text)
    text = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "_", text)
    return text.strip("_")


def _build_field_columns(columns: List[str]) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Map Project fields to CSV headers, and category names to CSV headers."""
    normalized: Dict[str, str] = {}
    for column in columns:
        key = _normalize_header(column)
        if key and key not in normalized:
            normalized[key] = column

    field_map: Dict[str, str] = {}
    for field, aliases in FIELD_ALIASES.items():
        for candidate in [field] + aliases:
            if candidate in normalized:
                field_map[field] = normalized[candidate]
                break

    mapped_headers = set(field_map.values())
    category_map: Dict[str, str] = {}
    for norm, original in normalized.items():
        if original in mapped_headers:
            continue
        for prefix in ("category_", "cat_"):
            if norm.startswith(prefix):
                suffix = norm[len(prefix):]
                if not suffix:
                    break
                cat_name = suffix.replace("_", " ").strip().title()
                category_map[cat_name] = original
                break
    return field_map, category_map


def _parse_number(raw: object, field: str) -> float:
    text = str(raw).strip()
    if text == "" or text.lower() in ("nan", "none", "null", "-"):
        raise ValueError(f"missing value for '{field}'")
    had_percent = "%" in text
    cleaned = text.replace(",", "")
    match = _NUMBER_PATTERN.search(cleaned)
    if match is None:
        raise ValueError(f"'{field}' is not a number: {text!r}")
    value = float(match.group(0))
    if had_percent:
        value /= 100.0
    elif field in RATIO_FIELDS and value > 1.0:
        value /= 100.0
    return value


def _parse_categories(raw_values: Dict[str, str]) -> Dict[str, float]:
    """Parse category proportions; percentage-style values (e.g. 45, 30, 25) are scaled to fractions."""
    parsed: Dict[str, float] = {}
    for cat_name, raw in raw_values.items():
        text = str(raw).strip()
        if text == "" or text.lower() == "nan":
            continue
        had_percent = "%" in text
        match = _NUMBER_PATTERN.search(text.replace(",", ""))
        if match is None:
            raise ValueError(f"category '{cat_name}' is not a number: {text!r}")
        value = float(match.group(0))
        if had_percent:
            value /= 100.0
        parsed[cat_name] = value
    if parsed and max(parsed.values()) > 1.0:
        parsed = {k: v / 100.0 for k, v in parsed.items()}
    return parsed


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

    raw_categories = {cat_name: row[column] for cat_name, column in category_map.items()}
    categories = _parse_categories(raw_categories)
    if not categories:
        raise ValueError("no category proportions found")

    name = _optional_text(row, field_map, "name", f"Store_{index + 1}")
    project = Project(
        name=name,
        city=_optional_text(row, field_map, "city"),
        area=_optional_text(row, field_map, "area"),
        business_circle_type=_optional_text(row, field_map, "business_circle_type", "mixed").lower(),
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
    field_map, category_map = _build_field_columns([str(c) for c in frame.columns])

    missing = [f for f in REQUIRED_NUMERIC_FIELDS if f not in field_map]
    if missing:
        raise ValueError("CSV header is missing required columns: " + ", ".join(missing))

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
