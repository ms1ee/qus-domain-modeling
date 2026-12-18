"""Bulk import of projects from CSV files (template: src/data/template.csv).

Column rules (header names are case-insensitive; spaces and hyphens become underscores):
- Project field names (name, city, area, business_circle_type, longitude, latitude,
  avg_item_price, daily_customers, conversion_rate, ingredient_cost_ratio,
  packaging_cost_ratio, monthly_rent, monthly_labor_cost, monthly_marketing_cost,
  commission_rate, platform_fee_rate, initial_investment and the optional
  platform_subsidy_rate, price_elasticity, category_influence).
- Category proportions: either columns named ``category_<name>`` or a single
  ``categories`` column formatted as ``name:ratio;name:ratio``.
- Ratio values given above 1 are treated as percentages and divided by 100.
"""
from __future__ import annotations

from dataclasses import MISSING, fields
from pathlib import Path
from typing import Dict, List, Optional, Union

import pandas as pd

from ..config import TEMPLATE_CSV
from .project_models import NUMERIC_FIELD_NAMES, Project

TEXT_FIELDS = ("city", "area", "business_circle_type")
NUMERIC_FIELDS = set(NUMERIC_FIELD_NAMES)
KNOWN_FIELDS = {f.name for f in fields(Project)}
DEFAULTS = {f.name: f.default for f in fields(Project) if f.default is not MISSING}
REQUIRED_NUMERIC = {
    f.name for f in fields(Project)
    if f.default is MISSING and f.name in NUMERIC_FIELDS
}


def _normalize_header(header: object) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _parse_number(text: str, column: str, row_no: int) -> float:
    raw = text.strip()
    is_percent = raw.endswith("%")
    if is_percent:
        raw = raw[:-1]
    try:
        value = float(raw.replace(",", ""))
    except ValueError as exc:
        raise ValueError(f"Row {row_no}: column '{column}' must be numeric, got {text!r}") from exc
    return value / 100.0 if is_percent else value


def _parse_ratio(text: str, label: str, row_no: int) -> float:
    value = _parse_number(text, label, row_no)
    if value > 1.0:
        value /= 100.0
    return value


def _parse_categories(values: Dict[str, str], row_no: int) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for column, value in values.items():
        if column.startswith("category_") and column not in KNOWN_FIELDS and value:
            name = column[len("category_"):]
            categories[name] = _parse_ratio(value, column, row_no)
    raw = values.get("categories", "")
    if raw:
        for part in raw.split(";"):
            if ":" not in part:
                continue
            name, ratio_text = part.split(":", 1)
            name = name.strip()
            if name and ratio_text.strip():
                categories[name] = _parse_ratio(ratio_text.strip(), "categories", row_no)
    return categories


def load_projects_from_csv(path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Read projects from a CSV file and extract their parameters.

    Rows without a project name are skipped. Raises ValueError with a row number
    when a required value is missing or malformed.
    """
    csv_path = Path(path) if path is not None else TEMPLATE_CSV
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    frame.columns = [_normalize_header(col) for col in frame.columns]

    projects: List[Project] = []
    for row_no, record in enumerate(frame.to_dict("records"), start=2):
        values = {str(key): str(val).strip() for key, val in record.items()}
        if not values.get("name"):
            continue

        kwargs: Dict[str, object] = {"name": values["name"]}
        for field_name in TEXT_FIELDS:
            if values.get(field_name):
                kwargs[field_name] = values[field_name]

        for field_name in NUMERIC_FIELDS:
            text = values.get(field_name, "")
            if text == "":
                continue
            value = _parse_number(text, field_name, row_no)
            if field_name.endswith(("_ratio", "_rate")) and value > 1.0:
                value /= 100.0
            kwargs[field_name] = value

        missing = sorted(f for f in REQUIRED_NUMERIC if f not in kwargs)
        if missing:
            raise ValueError(f"Row {row_no}: missing required values: {', '.join(missing)}")

        categories = _parse_categories(values, row_no)
        if not categories:
            raise ValueError(f"Row {row_no}: no category proportions found")
        kwargs["categories"] = categories

        for field_name, default in DEFAULTS.items():
            kwargs.setdefault(field_name, default)
        for field_name in TEXT_FIELDS:
            kwargs.setdefault(field_name, "")

        projects.append(Project.from_dict(kwargs))
    return projects
