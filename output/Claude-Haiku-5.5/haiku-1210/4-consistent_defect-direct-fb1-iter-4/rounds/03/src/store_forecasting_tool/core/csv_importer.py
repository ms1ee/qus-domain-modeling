"""Bulk CSV import of projects using src/data/template.csv as the template.

Columns are matched case-insensitively against the Project field names (common
aliases are accepted). Category proportions may be given as ``category_<name>``
or ``cat_<name>`` columns, or as a single ``categories`` column in JSON or
``name:ratio;name:ratio`` form. Ratio columns given in percent (e.g. 35 or
35%) are converted automatically.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import (
    CATEGORY_FIELD,
    NUMERIC_FIELDS,
    STRING_FIELDS,
    Project,
)
from .validators import validate_project


TEMPLATE_PATH: Path = Path(__file__).resolve().parents[2] / "data" / "template.csv"

RATIO_FIELDS = frozenset(
    {
        "conversion_rate",
        "ingredient_cost_ratio",
        "packaging_cost_ratio",
        "commission_rate",
        "platform_fee_rate",
    }
)

CATEGORY_PREFIXES: tuple[str, ...] = ("category_", "cat_")

COLUMN_ALIASES: dict[str, str] = {
    "project_name": "name",
    "store_name": "name",
    "store": "name",
    "district_type": "business_circle_type",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "region": "area",
    "district": "area",
    "lng": "longitude",
    "lon": "longitude",
    "long": "longitude",
    "lat": "latitude",
    "avg_price": "avg_item_price",
    "average_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "customers_per_day": "daily_customers",
    "daily_passenger_flow": "daily_customers",
    "conversion": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labour_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "promotion_cost": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
}


def normalize_column_name(name: Any) -> str:
    """Lower-case a column name and replace separators with underscores."""
    text = re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower())
    return text.strip("_")


def _canonical_column(name: Any) -> str:
    normalized = normalize_column_name(name)
    return COLUMN_ALIASES.get(normalized, normalized)


def _to_float(raw: Any) -> float:
    text = str(raw).strip()
    is_percent = text.endswith("%")
    text = text.rstrip("%").replace(",", "").strip()
    value = float(text)
    return value / 100.0 if is_percent else value


def _parse_category_text(text: str) -> dict[str, float]:
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return {str(k): _to_float(v) for k, v in data.items()}
    except (json.JSONDecodeError, ValueError, TypeError):
        pass
    separator = ";" if ";" in text else ","
    result: dict[str, float] = {}
    for part in text.split(separator):
        if not part.strip():
            continue
        if ":" in part:
            name, value = part.split(":", 1)
        elif "=" in part:
            name, value = part.split("=", 1)
        else:
            raise ValueError(f"cannot parse category entry '{part.strip()}'")
        result[name.strip()] = _to_float(value)
    return result


def parse_categories(row: dict[str, str]) -> dict[str, float]:
    """Extract category proportions from one CSV row."""
    categories: dict[str, float] = {}
    for column, raw in row.items():
        for prefix in CATEGORY_PREFIXES:
            if column.startswith(prefix) and len(column) > len(prefix):
                text = str(raw).strip()
                if text:
                    try:
                        categories[column[len(prefix):]] = _to_float(text)
                    except ValueError:
                        raise ValueError(
                            f"category '{column[len(prefix):]}' is not a number: {text!r}"
                        ) from None
                break
    if not categories:
        text = str(row.get(CATEGORY_FIELD, "")).strip()
        if text:
            categories = _parse_category_text(text)
    if categories:
        total = sum(categories.values())
        if total > 1.5:
            categories = {k: v / 100.0 for k, v in categories.items()}
    return categories


def _row_to_project(row: dict[str, str]) -> Project:
    kwargs: dict[str, Any] = {}
    for name in STRING_FIELDS:
        value = str(row.get(name, "")).strip()
        if not value:
            raise ValueError(f"'{name}' is empty")
        kwargs[name] = value
    for name in NUMERIC_FIELDS:
        raw = str(row.get(name, "")).strip()
        if not raw:
            raise ValueError(f"'{name}' is empty")
        try:
            value = _to_float(raw)
        except ValueError:
            raise ValueError(f"'{name}' is not a number: {raw!r}") from None
        if name in RATIO_FIELDS and value > 1.0:
            value /= 100.0
        kwargs[name] = value
    categories = parse_categories(row)
    if not categories:
        raise ValueError("no category proportions found")
    kwargs[CATEGORY_FIELD] = categories
    return Project(**kwargs)


def import_projects_from_csv(path: Path | str = TEMPLATE_PATH) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Returns ``(projects, errors)``. Rows with errors are skipped and described
    in ``errors``.
    """
    csv_path = Path(path)
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_canonical_column(column) for column in frame.columns]

    required = list(STRING_FIELDS) + list(NUMERIC_FIELDS)
    missing = [column for column in required if column not in frame.columns]
    if missing:
        return [], [f"missing required columns: {', '.join(missing)}"]

    projects: list[Project] = []
    errors: list[str] = []
    for position, record in enumerate(frame.to_dict(orient="records"), start=2):
        row = {str(k): ("" if v is None else str(v)) for k, v in record.items()}
        if not any(value.strip() for value in row.values()):
            continue
        try:
            project = _row_to_project(row)
        except ValueError as exc:
            errors.append(f"line {position}: {exc}")
            continue
        row_errors, _ = validate_project(project)
        if row_errors:
            errors.extend(f"line {position}: {message}" for message in row_errors)
            continue
        projects.append(project)
    return projects, errors


def extract_key_metrics(project: Project) -> dict[str, Any]:
    """Extract key metrics for an imported project."""
    monthly_orders = project.daily_customers * project.conversion_rate * 30.0
    categories = project.categories or {}
    top_category = max(categories, key=categories.get) if categories else ""
    return {
        "name": project.name,
        "city": project.city,
        "area": project.area,
        "business_circle_type": project.business_circle_type,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "estimated_monthly_orders": monthly_orders,
        "estimated_monthly_revenue": monthly_orders * project.avg_item_price,
        "initial_investment": project.initial_investment,
        "top_category": top_category,
    }
