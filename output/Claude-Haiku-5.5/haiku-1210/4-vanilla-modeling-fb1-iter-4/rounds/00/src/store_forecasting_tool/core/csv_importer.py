"""Bulk import of store parameters from CSV files using src/data/template.csv as template."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_models import Project, parse_categories

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

_STR_FIELDS = ("name", "city", "area", "business_circle_type")
_FLOAT_FIELDS = (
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


def _normalise_column(column: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(column).strip().lower())


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return str(value).strip() == ""


def _to_float(value: Any, default: float) -> float:
    if _is_missing(value):
        return default
    text = str(value).strip().replace(",", "")
    is_percent = text.endswith("%")
    text = text.rstrip("%")
    try:
        number = float(text)
    except ValueError:
        return default
    return number / 100.0 if is_percent else number


def _categories_from_row(row: Dict[str, Any], raw_text: Optional[Any]) -> Dict[str, float]:
    if not _is_missing(raw_text):
        parsed = parse_categories(str(raw_text))
        if parsed:
            return parsed
    # Fallback: columns named category_<name> holding proportions.
    result: Dict[str, float] = {}
    for key, value in row.items():
        if key.startswith("category_") and not _is_missing(value):
            value_f = _to_float(value, 0.0)
            if value_f > 0:
                result[key[len("category_"):]] = value_f
    return result


def import_projects_from_csv(file_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import store projects from a CSV file.

    Column names are matched case-insensitively (spaces/hyphens become underscores).
    Missing columns fall back to Project defaults. Key metrics are extracted into Project fields.
    """
    path = Path(file_path) if file_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame.columns = [_normalise_column(c) for c in frame.columns]
    defaults = Project(name="default")

    projects: List[Project] = []
    for index, raw_row in enumerate(frame.to_dict(orient="records")):
        row = {k: v for k, v in raw_row.items()}
        if all(_is_missing(v) for v in row.values()):
            continue

        kwargs: Dict[str, Any] = {}
        name_value = row.get("name")
        kwargs["name"] = str(name_value).strip() if not _is_missing(name_value) else f"store_{index + 1}"

        for field_name in _STR_FIELDS:
            if field_name == "name":
                continue
            if field_name in row and not _is_missing(row[field_name]):
                kwargs[field_name] = str(row[field_name]).strip()

        for field_name in _FLOAT_FIELDS:
            if field_name in row:
                kwargs[field_name] = _to_float(row[field_name], float(getattr(defaults, field_name)))

        kwargs["categories"] = _categories_from_row(row, row.get("categories"))
        projects.append(Project(**kwargs))

    return projects
