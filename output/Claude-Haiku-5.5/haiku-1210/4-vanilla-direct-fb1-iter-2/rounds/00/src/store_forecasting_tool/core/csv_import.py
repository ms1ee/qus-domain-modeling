"""Bulk import of projects from CSV files.

The template file src/data/template.csv is the reference layout. Column headers are
normalised (lower case, non-alphanumeric characters replaced by underscores) and matched
against the Project field names and a set of common aliases. Category composition can be
supplied either with columns named ``category_<name>`` / ``cat_<name>`` holding ratios
(or percentages). Missing values fall back to the Project defaults.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import Project
from .validation import validate_project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

CATEGORY_PREFIXES = ("category_", "cat_")

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

NUMERIC_FIELDS = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("project_name", "store_name", "store", "project"),
    "city": ("city_name",),
    "area": ("region", "district", "area_name"),
    "business_circle_type": (
        "business_district_type",
        "business_circle",
        "district_type",
        "circle_type",
        "business_type",
    ),
    "longitude": ("lng", "lon", "long"),
    "latitude": ("lat",),
    "avg_item_price": ("average_price", "avg_price", "unit_price", "item_price", "average_item_price"),
    "daily_customers": ("daily_passenger_flow", "passenger_flow", "daily_traffic", "exposure", "daily_exposure"),
    "conversion_rate": ("in_store_conversion_rate", "instore_conversion_rate", "store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_ratio", "food_cost_ratio", "ingredient_cost"),
    "packaging_cost_ratio": ("packaging_ratio", "packaging_cost"),
    "monthly_rent": ("rent", "rent_monthly"),
    "monthly_labor_cost": ("labor_cost", "labor", "monthly_labor", "personnel_cost", "salary_cost"),
    "monthly_marketing_cost": ("marketing_cost", "marketing", "promotion_cost", "monthly_promotion_cost"),
    "commission_rate": ("platform_commission_rate", "commission"),
    "platform_fee_rate": ("service_fee_rate", "platform_service_fee_rate", "platform_fee"),
    "initial_investment": ("investment", "capex", "initial_capital", "total_investment"),
    "platform_subsidy_rate": ("subsidy_rate", "subsidy"),
    "price_elasticity": ("elasticity", "price_elasticity_coefficient"),
    "category_influence_factor": ("category_factor",),
}


def _normalise_header(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _parse_number(raw: Any) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if text == "" or text.lower() in ("nan", "none", "null", "-", "n/a"):
        return None
    is_percent = text.endswith("%")
    text = text.replace("%", "").replace(",", "").replace("\uffe5", "").replace("\u00a5", "").strip()
    try:
        value = float(text)
    except ValueError:
        return None
    if is_percent:
        value /= 100.0
    return value


def _read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="gbk")


def _extract_categories(row: pd.Series, category_columns: list[str]) -> dict[str, float]:
    categories: dict[str, float] = {}
    for column in category_columns:
        value = _parse_number(row[column])
        if value is None or value <= 0:
            continue
        if value > 1.0:
            value /= 100.0
        if column.startswith("category_"):
            name = column[len("category_"):]
        else:
            name = column[len("cat_"):]
        categories[name.replace("_", " ")] = value
    total = sum(categories.values())
    if total > 0 and abs(total - 1.0) > 0.01:
        categories = {key: value / total for key, value in categories.items()}
    return categories


def import_projects_from_csv(path: Path | str = TEMPLATE_PATH) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Returns (projects, messages), where messages lists conversion notes, defaults used
    and validation errors/warnings found for each imported row.
    """
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = _read_csv(csv_path)
    frame.columns = [_normalise_header(column) for column in frame.columns]
    columns = set(frame.columns)

    column_map: dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for candidate in (field_name,) + aliases:
            if candidate in columns:
                column_map[field_name] = candidate
                break

    category_columns = [col for col in frame.columns if col.startswith(CATEGORY_PREFIXES)]

    projects: list[Project] = []
    messages: list[str] = []

    for index, row in frame.iterrows():
        row_label = f"row {index + 2}"
        kwargs: dict[str, Any] = {}
        for field_name, column in column_map.items():
            raw = row[column]
            if field_name in TEXT_FIELDS:
                text = str(raw).strip()
                if text:
                    kwargs[field_name] = text
            elif field_name in NUMERIC_FIELDS:
                value = _parse_number(raw)
                if value is None:
                    messages.append(f"{row_label}: '{column}' is empty or invalid; default used.")
                    continue
                if ("rate" in field_name or "ratio" in field_name) and 1.0 < value <= 100.0:
                    value /= 100.0
                    messages.append(f"{row_label}: '{column}' interpreted as a percentage.")
                kwargs[field_name] = value

        if category_columns:
            categories = _extract_categories(row, category_columns)
            if categories:
                kwargs["categories"] = categories

        if "name" not in kwargs:
            kwargs["name"] = f"store_{index + 1}"

        project = Project(**kwargs)
        validation = validate_project(project)
        for message in validation["errors"]:
            messages.append(f"{row_label} [{project.name}] error: {message}")
        for message in validation["warnings"]:
            messages.append(f"{row_label} [{project.name}] warning: {message}")
        projects.append(project)

    if not projects:
        messages.append("The CSV file contains no data rows.")
    return projects, messages
