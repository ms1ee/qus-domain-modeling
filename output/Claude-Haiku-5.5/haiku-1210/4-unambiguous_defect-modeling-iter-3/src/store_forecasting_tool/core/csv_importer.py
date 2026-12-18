"""Bulk CSV import of store projects, using src/data/template.csv as the import template.

Column matching is done on normalized headers (lower case, non-alphanumeric characters
replaced by underscores). Category proportions may be given as ``category_<name>`` (or
``cat_<name>`` / ``proportion_<name>``) columns, or as a single ``categories`` column
in the form ``name:ratio;name:ratio`` or JSON.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import RULES, Project

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
TEMPLATE_PATH = DATA_DIR / "template.csv"

_FIELD_ALIASES: dict[str, str] = {
    "store_name": "name",
    "store": "name",
    "project_name": "name",
    "region": "area",
    "district": "area",
    "district_type": "business_circle_type",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "business_circle": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "long": "longitude",
    "price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "avg_price": "avg_item_price",
    "daily_customer": "daily_customers",
    "daily_traffic": "daily_customers",
    "passing_customers": "daily_customers",
    "conversion": "conversion_rate",
    "order_conversion_rate": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labor": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "subsidy": "subsidy_rate",
    "elasticity": "price_elasticity",
    "price_elasticity_coefficient": "price_elasticity",
    "category": "categories",
    "category_composition": "categories",
}
_STRING_FIELDS = {"name", "city", "area", "business_circle_type"}
_NUMERIC_FIELDS = {rule.attribute_name for rule in RULES}
_RATE_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
}
_CATEGORY_PATTERN = re.compile(r"^(?:category|cat|proportion)_(.+)$")


def _normalize_header(header: Any) -> str:
    text = str(header).strip().lower()
    return re.sub(r"[^a-z0-9_]+", "_", text).strip("_")


def _parse_number(text: str) -> float:
    cleaned = text.strip().replace(",", "")
    is_percent = cleaned.endswith("%")
    if is_percent:
        cleaned = cleaned[:-1].strip()
    value = float(cleaned)
    return value / 100.0 if is_percent else value


def _parse_categories_text(text: str) -> dict[str, float]:
    stripped = text.strip()
    if stripped.startswith("{"):
        data = json.loads(stripped)
        return {str(k): float(v) for k, v in data.items()}
    result: dict[str, float] = {}
    for part in re.split(r"[;,]", stripped):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, value = part.split(":", 1)
        elif "=" in part:
            name, value = part.split("=", 1)
        else:
            raise ValueError(f"invalid category entry '{part}'")
        result[name.strip()] = _parse_number(value)
    return result


def _row_to_project(row: dict[str, Any], index: int) -> Project | None:
    values: dict[str, Any] = {}
    categories: dict[str, float] = {}

    for column, raw in row.items():
        text = "" if raw is None else str(raw).strip()
        if not text:
            continue
        field_name = _FIELD_ALIASES.get(column, column)

        try:
            if field_name == "categories":
                categories.update(_parse_categories_text(text))
                continue
            if field_name in _STRING_FIELDS:
                values[field_name] = text
                continue
            if field_name in _NUMERIC_FIELDS:
                number = _parse_number(text)
                if field_name in _RATE_FIELDS and 1.0 < number <= 100.0:
                    number /= 100.0
                values[field_name] = number
                continue
            match = _CATEGORY_PATTERN.match(column)
            if match:
                number = _parse_number(text)
                if 1.0 < number <= 100.0:
                    number /= 100.0
                categories[match.group(1)] = number
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Row {index}, column '{column}': invalid value '{text}' ({exc})") from exc

    if not values and not categories:
        return None
    values.setdefault("name", f"store_{index}")

    if categories:
        total = sum(categories.values())
        if 1.5 < total <= 150.0:
            categories = {k: v / 100.0 for k, v in categories.items()}

    return Project(categories=categories, **values)


def import_projects_from_csv(csv_path: str | Path = TEMPLATE_PATH) -> list[Project]:
    """Import store projects from a CSV file.

    Args:
        csv_path: Path to the CSV file (defaults to src/data/template.csv).

    Returns:
        A list of Project objects, one per non-empty row.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_header(column) for column in frame.columns]

    projects: list[Project] = []
    for index, row in enumerate(frame.to_dict(orient="records"), start=1):
        project = _row_to_project(row, index)
        if project is not None:
            projects.append(project)
    return projects
