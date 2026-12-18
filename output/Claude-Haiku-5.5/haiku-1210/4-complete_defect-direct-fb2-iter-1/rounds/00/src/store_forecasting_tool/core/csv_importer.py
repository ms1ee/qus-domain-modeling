"""Bulk import of projects from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import math
import re
from pathlib import Path

import pandas as pd

from .project_models import Project

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region", "area_region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_type",
        "circle_type",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic", "passenger_flow"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "conversion"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

TEXT_FIELDS = {"name", "city", "area", "business_circle_type"}
RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}
CATEGORY_SUFFIXES = ("_ratio", "_proportion", "_pct", "_percent", "_share")


def _normalize_column(column: object) -> str:
    return str(column).strip().lower().replace(" ", "_").replace("-", "_")


def _pick(row: dict[str, str], aliases: tuple[str, ...]) -> str:
    for alias in aliases:
        value = row.get(alias, "")
        if value != "":
            return value
    return ""


def _parse_number(text: str) -> float:
    cleaned = text.replace(",", "").replace("%", "").strip()
    return float(cleaned)


def _parse_ratio(text: str) -> float:
    value = _parse_number(text)
    if "%" in text or value > 1.0:
        value = value / 100.0
    return value


def _extract_categories(row: dict[str, str], warnings: list[str], line_no: int) -> dict[str, float]:
    categories: dict[str, float] = {}
    for column, value in row.items():
        if value == "":
            continue
        if column == "categories":
            for chunk in re.split(r"[;,]", value):
                if ":" not in chunk:
                    continue
                cat_name, cat_value = chunk.split(":", 1)
                try:
                    categories[cat_name.strip().lower()] = _parse_ratio(cat_value.strip())
                except ValueError:
                    warnings.append(f"Line {line_no}: invalid category ratio '{chunk.strip()}'.")
            continue
        if not (column.startswith("category_") or column.startswith("cat_")):
            continue
        cat_name = column.split("_", 1)[1]
        for suffix in CATEGORY_SUFFIXES:
            if cat_name.endswith(suffix):
                cat_name = cat_name[: -len(suffix)]
                break
        if not cat_name:
            continue
        try:
            categories[cat_name] = _parse_ratio(value)
        except ValueError:
            warnings.append(f"Line {line_no}: invalid value '{value}' for column '{column}'.")
    return categories


def import_projects_from_csv(csv_path: str | Path) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Key metrics are extracted by column name (aliases supported). Missing numeric
    values fall back to the Project defaults, with a warning.

    Returns:
        (projects, warnings)

    Raises:
        FileNotFoundError: if the CSV file does not exist.
    """
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame.columns = [_normalize_column(c) for c in frame.columns]

    defaults = Project()
    projects: list[Project] = []
    warnings: list[str] = []

    for index, raw_row in frame.iterrows():
        row = {str(k): str(v).strip() for k, v in raw_row.items()}
        if all(value == "" for value in row.values()):
            continue
        line_no = int(index) + 2
        kwargs: dict[str, object] = {}

        for field_name, aliases in FIELD_ALIASES.items():
            raw = _pick(row, aliases)
            if field_name in TEXT_FIELDS:
                kwargs[field_name] = raw
                continue
            default_value = getattr(defaults, field_name)
            if raw == "":
                kwargs[field_name] = default_value
                continue
            try:
                value = _parse_ratio(raw) if field_name in RATIO_FIELDS else _parse_number(raw)
            except ValueError:
                warnings.append(
                    f"Line {line_no}: invalid number '{raw}' for {field_name}; default used."
                )
                kwargs[field_name] = default_value
                continue
            if not math.isfinite(value):
                warnings.append(f"Line {line_no}: non-finite {field_name}; default used.")
                value = default_value
            kwargs[field_name] = value

        if not kwargs.get("name"):
            kwargs["name"] = f"project_{line_no - 1}"
        kwargs["categories"] = _extract_categories(row, warnings, line_no)
        projects.append(Project(**kwargs))

    return projects, warnings
