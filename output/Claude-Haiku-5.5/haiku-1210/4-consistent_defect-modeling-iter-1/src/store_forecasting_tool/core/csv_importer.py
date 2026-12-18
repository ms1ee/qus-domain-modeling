"""Bulk CSV import of store projects, using src/data/template.csv as the template.

Column matching is case-insensitive and tolerant of common aliases. Categories can be
given either as a single ``categories`` column (``"Rice bowls:0.5;Sides:0.3;Drinks:0.2"``)
or as one ``category_<name>`` column per category (e.g. ``category_rice_bowls``).
Percent strings such as ``35%`` are converted to fractions.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .project_models import PROJECT_NUMERIC_FIELDS, SRC_DIR, Project

TEMPLATE_PATH = SRC_DIR / "data" / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
OPTIONAL_TEXT_FIELDS = ("city", "area", "business_circle_type")

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "store_name"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type", "business_type"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio",),
    "packaging_cost_ratio": ("packaging_cost_ratio",),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost"),
    "commission_rate": ("commission_rate",),
    "platform_fee_rate": ("platform_fee_rate",),
    "initial_investment": ("initial_investment", "investment"),
}


def get_template_path() -> Path:
    """Return the path of the CSV import template."""
    return TEMPLATE_PATH


def _normalize_column(column: Any) -> str:
    text = str(column).strip().lower()
    return re.sub(r"[\s\-]+", "_", text)


def _parse_number(text: Any, column: str, row_no: int) -> float:
    raw = str(text).strip().replace(",", "")
    if raw == "":
        raise ValueError(f"Row {row_no}: column '{column}' is empty.")
    is_percent = raw.endswith("%")
    if is_percent:
        raw = raw[:-1].strip()
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"Row {row_no}: column '{column}' has a non-numeric value {text!r}.") from exc
    return value / 100.0 if is_percent else value


def _parse_categories(row: Dict[str, Any], columns: List[str], row_no: int) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    if "categories" in row and str(row["categories"]).strip():
        for part in re.split(r"[;|]", str(row["categories"])):
            if not part.strip():
                continue
            pieces = re.split(r"[:=]", part, maxsplit=1)
            if len(pieces) != 2:
                raise ValueError(f"Row {row_no}: category entry {part!r} must look like 'name:0.5'.")
            categories[pieces[0].strip()] = _parse_number(pieces[1], "categories", row_no)
    for column in columns:
        if not column.startswith("category_"):
            continue
        value = row.get(column, "")
        if str(value).strip() == "":
            continue
        category_name = column[len("category_"):]
        categories[category_name] = _parse_number(value, column, row_no)
    if not categories:
        raise ValueError(f"Row {row_no}: no category proportions found (use a 'categories' "
                         "column or 'category_<name>' columns).")
    return categories


def import_projects_from_csv(file_path: Optional[str] = None) -> List[Project]:
    """Import store projects from a CSV file. Defaults to the template file."""
    path = Path(file_path) if file_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_column(column) for column in frame.columns]
    columns = list(frame.columns)

    projects: List[Project] = []
    for row_no, row in enumerate(frame.to_dict(orient="records"), start=2):
        if all(str(value).strip() == "" for value in row.values()):
            continue

        values: Dict[str, Any] = {}
        for field, aliases in FIELD_ALIASES.items():
            column = next((alias for alias in aliases if alias in row), None)
            if column is None:
                if field in OPTIONAL_TEXT_FIELDS:
                    values[field] = ""
                    continue
                raise ValueError(f"CSV is missing a column for '{field}' "
                                 f"(accepted names: {', '.join(aliases)}).")
            if field in TEXT_FIELDS:
                values[field] = str(row[column]).strip()
            else:
                values[field] = _parse_number(row[column], column, row_no)

        if not values["name"]:
            raise ValueError(f"Row {row_no}: store name is empty.")

        categories = _parse_categories(row, columns, row_no)
        kwargs = {
            "name": values["name"],
            "city": values["city"],
            "area": values["area"],
            "business_circle_type": values["business_circle_type"],
            "categories": categories,
        }
        for field in PROJECT_NUMERIC_FIELDS:
            kwargs[field] = values[field]
        projects.append(Project(**kwargs))

    if not projects:
        raise ValueError(f"No data rows found in {path}.")
    return projects
