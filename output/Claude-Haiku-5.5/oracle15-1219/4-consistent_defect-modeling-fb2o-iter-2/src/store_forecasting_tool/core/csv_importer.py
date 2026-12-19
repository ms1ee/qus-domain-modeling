"""Bulk CSV import of store projects using ``src/data/template.csv`` as template."""

from __future__ import annotations

import json
import re
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_io import DATA_DIR
from .project_models import NUMERIC_FIELDS, Project

TEMPLATE_PATH = DATA_DIR / "template.csv"

# Alternative column names accepted for each project field.
_ALIASES: Dict[str, tuple] = {
    "area": ("region", "district"),
    "business_circle_type": ("business_district_type", "district_type", "business_circle"),
    "avg_item_price": ("average_item_price", "customer_unit_price", "unit_price"),
    "daily_customers": ("daily_customer_flow", "daily_passenger_flow"),
    "conversion_rate": ("order_conversion_rate",),
    "ingredient_cost_ratio": ("ingredient_ratio",),
    "packaging_cost_ratio": ("packaging_ratio",),
    "monthly_rent": ("rent",),
    "monthly_labor_cost": ("labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("marketing_cost", "promotion_cost"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee",),
    "initial_investment": ("investment",),
}

_REQUIRED_NUMERIC = ("avg_item_price", "daily_customers", "conversion_rate")
_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


def _normalize_column(column: Any) -> str:
    text = str(column).strip().lower()
    text = re.sub(r"\(.*?\)", "", text)
    text = re.sub(r"[\s\-/]+", "_", text).strip("_")
    return text


def _parse_number(value: Any) -> Optional[float]:
    text = str(value).strip()
    if text == "":
        return None
    is_percent = "%" in text
    text = text.replace(",", "").replace("%", "").strip()
    number = float(text)
    if is_percent:
        number /= 100.0
    return number


def _parse_categories(row: Dict[str, Any], columns: List[str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for column in columns:
        if column.startswith("category_"):
            name = column[len("category_"):]
            number = _parse_number(row[column])
            if number is None:
                continue
            if number > 1:
                number /= 100.0
            categories[name] = number
    if categories or "categories" not in row:
        return categories

    raw = str(row.get("categories", "")).strip()
    if not raw:
        return categories
    try:
        parsed = json.loads(raw)
        return {str(k): float(v) for k, v in parsed.items()}
    except (ValueError, AttributeError):
        pass
    for part in re.split(r"[;,]", raw):
        if ":" not in part:
            continue
        name, ratio = part.split(":", 1)
        number = float(ratio.strip().replace("%", ""))
        if number > 1:
            number /= 100.0
        categories[name.strip()] = number
    return categories


def _build_project(row: Dict[str, Any], columns: List[str], index: int) -> Project:
    values: Dict[str, Any] = {}
    for field_name in _TEXT_FIELDS:
        candidates = (field_name,) + _ALIASES.get(field_name, ())
        value = ""
        for candidate in candidates:
            if candidate in row and str(row[candidate]).strip():
                value = str(row[candidate]).strip()
                break
        values[field_name] = value
    if not values["name"]:
        values["name"] = f"Store_{index + 1}"

    for field_name in NUMERIC_FIELDS:
        candidates = (field_name,) + _ALIASES.get(field_name, ())
        number: Optional[float] = None
        for candidate in candidates:
            if candidate in row:
                number = _parse_number(row[candidate])
                if number is not None:
                    break
        if number is None:
            if field_name in _REQUIRED_NUMERIC:
                raise ValueError(f"missing required value '{field_name}'")
            number = 0.0
        values[field_name] = number

    values["categories"] = _parse_categories(row, columns)
    return Project(**values)


def import_projects_from_csv(
    csv_path: Union[str, Path] = TEMPLATE_PATH,
) -> List[Project]:
    """Import store projects from a CSV file.

    Column names are normalised (case, spaces and hyphens). Category shares can
    be given as ``category_<name>`` columns or as a single ``categories`` column
    such as ``Rice:0.5;Noodles:0.3``. Rows with missing required values are
    skipped with a warning.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_column(col) for col in frame.columns]
    columns = list(frame.columns)

    projects: List[Project] = []
    for index, record in enumerate(frame.to_dict(orient="records")):
        try:
            projects.append(_build_project(record, columns, index))
        except (ValueError, TypeError) as exc:
            warnings.warn(f"CSV row {index + 2} skipped: {exc}")
    return projects


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Return the key metrics extracted from an imported project."""
    return {
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
    }
