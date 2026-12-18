"""Bulk import of store projects from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import math
import re
from pathlib import Path

import pandas as pd

from .config import DEFAULT_NUMERIC_VALUES, DEFAULT_TEXT_VALUES, TEMPLATE_CSV_PATH
from .project_models import Project

RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

COLUMN_ALIASES = {
    "name": ("name", "project_name", "store_name", "store", "shop_name"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": ("business_circle_type", "business_district_type", "business_type", "circle_type"),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_customers", "daily_customer_count", "daily_traffic", "exposure_customers"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "ingredient_cost"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio", "packaging_cost"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

CATEGORY_PREFIX = "category_"
CATEGORY_COLUMN_ALIASES = ("categories", "category_composition", "category_proportions")
MISSING_MARKERS = {"", "nan", "none", "null", "n/a"}


def _normalize_column(name: object) -> str:
    return re.sub(r"[\s\-]+", "_", str(name).strip().lower())


def _cell(row: dict[str, str], aliases: tuple[str, ...]) -> str | None:
    for alias in aliases:
        if alias in row:
            text = str(row[alias]).strip()
            if text.lower() not in MISSING_MARKERS:
                return text
    return None


def _parse_number(text: str | None) -> float | None:
    """Parse a number; accepts thousands separators and percent suffixes."""
    if text is None:
        return None
    stripped = str(text).strip().replace(",", "")
    if not stripped:
        return None
    is_percent = stripped.endswith("%")
    try:
        value = float(stripped.rstrip("%").strip())
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return value / 100.0 if is_percent else value


def parse_category_text(text: str, normalize: bool = False) -> dict[str, float]:
    """Parse 'name:ratio' pairs separated by commas, semicolons or pipes."""
    result: dict[str, float] = {}
    for token in re.split(r"[;|,]", text):
        token = token.strip()
        if not token:
            continue
        parts = re.split(r"[:=]", token, maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"Invalid category entry '{token}'; use the form name:ratio.")
        name = parts[0].strip()
        ratio = _parse_number(parts[1])
        if not name:
            raise ValueError(f"Category name is missing in '{token}'.")
        if ratio is None:
            raise ValueError(f"Category ratio for '{name}' is not a number.")
        result[name] = ratio
    if not result:
        raise ValueError("No category entries were given.")
    if normalize:
        total = sum(result.values())
        if total > 0:
            result = {key: value / total for key, value in result.items()}
    return result


def _text_value(row: dict[str, str], field: str) -> str:
    return _cell(row, COLUMN_ALIASES[field]) or DEFAULT_TEXT_VALUES.get(field, "")


def _number_value(row: dict[str, str], field: str) -> float:
    value = _parse_number(_cell(row, COLUMN_ALIASES[field]))
    if value is None:
        return float(DEFAULT_NUMERIC_VALUES[field])
    if field in RATE_FIELDS and value > 1.0:
        value /= 100.0
    return value


def _categories(row: dict[str, str]) -> dict[str, float]:
    categories: dict[str, float] = {}
    for column, text in row.items():
        if column.startswith(CATEGORY_PREFIX) and column not in CATEGORY_COLUMN_ALIASES:
            value = _parse_number(text)
            label = column[len(CATEGORY_PREFIX):].replace("_", " ").strip()
            if value is not None and value > 0 and label:
                categories[label] = value
    combined = _cell(row, CATEGORY_COLUMN_ALIASES)
    if combined:
        categories.update(parse_category_text(combined))
    if not categories:
        return {"General": 1.0}
    total = sum(categories.values())
    if total <= 0:
        return {"General": 1.0}
    return {key: value / total for key, value in categories.items()}


def import_projects_from_csv(csv_path: str | Path | None = None) -> list[Project]:
    """Import one project per CSV row. Key metrics are extracted into the Project model.

    Columns are matched by name (case-insensitive, aliases supported). Missing
    values fall back to defaults. Category composition may be given as
    ``category_<name>`` columns or as a ``categories`` column ("name:ratio;...").
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_column(column) for column in frame.columns]

    projects: list[Project] = []
    for position, record in enumerate(frame.to_dict(orient="records"), start=1):
        row = {str(key): ("" if value is None else str(value)) for key, value in record.items()}
        try:
            categories = _categories(row)
        except ValueError as exc:
            raise ValueError(f"Row {position}: {exc}") from exc
        project = Project(
            name=_cell(row, COLUMN_ALIASES["name"]) or f"Store_{position}",
            city=_text_value(row, "city"),
            area=_text_value(row, "area"),
            business_circle_type=_text_value(row, "business_circle_type"),
            longitude=_number_value(row, "longitude"),
            latitude=_number_value(row, "latitude"),
            categories=categories,
            avg_item_price=_number_value(row, "avg_item_price"),
            daily_customers=_number_value(row, "daily_customers"),
            conversion_rate=_number_value(row, "conversion_rate"),
            ingredient_cost_ratio=_number_value(row, "ingredient_cost_ratio"),
            packaging_cost_ratio=_number_value(row, "packaging_cost_ratio"),
            monthly_rent=_number_value(row, "monthly_rent"),
            monthly_labor_cost=_number_value(row, "monthly_labor_cost"),
            monthly_marketing_cost=_number_value(row, "monthly_marketing_cost"),
            commission_rate=_number_value(row, "commission_rate"),
            platform_fee_rate=_number_value(row, "platform_fee_rate"),
            initial_investment=_number_value(row, "initial_investment"),
        )
        projects.append(project)
    return projects
