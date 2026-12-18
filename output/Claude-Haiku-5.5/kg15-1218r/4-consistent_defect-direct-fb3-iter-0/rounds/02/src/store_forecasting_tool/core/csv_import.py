"""Bulk CSV import of projects, using src/data/template.csv as the template."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Union

import pandas as pd

from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    NUMERIC_FIELDS,
    Project,
)

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

CATEGORY_COLUMN_PREFIX = "category_"
TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
REQUIRED_FIELDS = (
    "name",
    "city",
    "area",
    "business_circle_type",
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
)
OPTIONAL_DEFAULTS: Dict[str, float] = {
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence": DEFAULT_CATEGORY_INFLUENCE,
}


def _normalise_header(name: str) -> str:
    return str(name).strip().lower().replace(" ", "_").replace("-", "_")


def _parse_number(raw: str, field_name: str) -> float:
    text = str(raw).strip().replace(",", "")
    try:
        if text.endswith("%"):
            return float(text[:-1]) / 100.0
        return float(text)
    except ValueError as exc:
        raise ValueError(f"Invalid value {raw!r} for column '{field_name}'") from exc


def _parse_categories(row: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    raw = row.get("categories", "").strip()
    if raw:
        for item in re.split(r"[;,]", raw):
            if ":" not in item:
                continue
            key, value = item.split(":", 1)
            if key.strip():
                categories[key.strip()] = _parse_number(value, f"categories:{key.strip()}")
    for column, value in row.items():
        if column.startswith(CATEGORY_COLUMN_PREFIX) and str(value).strip():
            key = column[len(CATEGORY_COLUMN_PREFIX):]
            categories[key] = _parse_number(value, column)
    return categories


def _row_to_project(row: Dict[str, str], line_no: int) -> Optional[Project]:
    if not str(row.get("name", "")).strip():
        return None
    kwargs: Dict[str, object] = {}
    for field_name in TEXT_FIELDS:
        kwargs[field_name] = str(row.get(field_name, "")).strip()
    for field_name in NUMERIC_FIELDS:
        raw = str(row.get(field_name, "")).strip()
        if raw == "":
            if field_name in OPTIONAL_DEFAULTS:
                kwargs[field_name] = OPTIONAL_DEFAULTS[field_name]
                continue
            raise ValueError(f"Row {line_no}: missing value for '{field_name}'")
        kwargs[field_name] = _parse_number(raw, field_name)
    categories = _parse_categories(row)
    if not categories:
        raise ValueError(f"Row {line_no}: no category ratios found")
    kwargs["categories"] = categories
    return Project(**kwargs)  # type: ignore[arg-type]


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import projects from a CSV file (defaults to the template path).

    Column names are matched case-insensitively with spaces/hyphens treated as underscores.
    Category ratios come from columns named category_<name> or from a 'categories' column
    formatted as 'main:0.5;side:0.3;beverage:0.2'.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalise_header(column) for column in frame.columns]

    missing = [field_name for field_name in REQUIRED_FIELDS if field_name not in frame.columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    projects: List[Project] = []
    for index, row in enumerate(frame.to_dict(orient="records")):
        project = _row_to_project({k: str(v) for k, v in row.items()}, index + 2)
        if project is not None:
            projects.append(project)
    return projects
