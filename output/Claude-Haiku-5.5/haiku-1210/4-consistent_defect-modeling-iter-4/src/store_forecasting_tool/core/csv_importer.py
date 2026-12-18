"""Bulk import of projects from CSV, using src/data/template.csv as the template.

Column headers are matched case-insensitively and ignoring spaces, underscores
and hyphens against the Project attribute names (and a few aliases).
Category shares can be given either as a single ``categories`` column
(``Drink:30;Meal:50;Dessert:20``) or as ``category_<name>`` columns.
Rate columns may be given as fractions (0.3) or percentages (30).
"""

from __future__ import annotations

import re
from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

import pandas as pd

from .paths import TEMPLATE_PATH
from .project_models import NUMERIC_FIELDS, Project

RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
REQUIRED_NUMERIC = ("avg_item_price",)

DEFAULT_VALUES: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "daily_customers": 0.0,
    "conversion_rate": 0.30,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
}

ALIASES = {
    "storename": "name",
    "store": "name",
    "businessdistricttype": "business_circle_type",
    "region": "area",
    "lng": "longitude",
    "lon": "longitude",
    "lat": "latitude",
    "investment": "initial_investment",
    "laborcost": "monthly_labor_cost",
    "marketingcost": "monthly_marketing_cost",
}


def _norm(text: str) -> str:
    return re.sub(r"[^0-9a-z]", "", str(text).strip().lower())


_FIELD_LOOKUP: Dict[str, str] = {
    _norm(f.name): f.name for f in fields(Project) if f.name != "categories"
}
_FIELD_LOOKUP.update(ALIASES)


def _to_float(text: str, column: str, row_no: int) -> float:
    try:
        return float(str(text).replace(",", "").strip())
    except ValueError as exc:
        raise ValueError(f"Row {row_no}, column '{column}': '{text}' is not a number") from exc


def _parse_category_text(text: str, row_no: int) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", text):
        part = part.strip()
        if not part:
            continue
        match = re.match(r"^(.+?)\s*[:=]\s*(.+)$", part)
        if not match:
            raise ValueError(f"Row {row_no}: category entry '{part}' must look like Name:Share")
        share = _to_float(match.group(2), "categories", row_no)
        result[match.group(1).strip()] = share / 100.0 if share > 1 else share
    return result


def read_projects_from_csv(file_path: Union[str, Path] = TEMPLATE_PATH) -> List[Project]:
    """Read every non-empty row of a CSV file as a Project."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")

    column_map: Dict[str, Tuple[str, Any]] = {}
    for header in frame.columns:
        text = str(header).strip()
        key = _norm(text)
        cat_match = re.match(r"^\s*category[\s_\-:]+(.+)$", text, re.IGNORECASE)
        if key == "categories":
            column_map[text] = ("categories", None)
        elif cat_match:
            column_map[text] = ("category", cat_match.group(1).strip())
        elif key in _FIELD_LOOKUP:
            column_map[text] = ("field", _FIELD_LOOKUP[key])
    if not column_map:
        raise ValueError("No recognised columns found in the CSV file")

    projects: List[Project] = []
    for index, row in frame.iterrows():
        row_no = int(index) + 2  # header is line 1
        values: Dict[str, str] = {}
        categories: Dict[str, float] = {}
        category_text = ""
        empty_row = True

        for header, (kind, target) in column_map.items():
            raw = str(row[header]).strip()
            if raw:
                empty_row = False
            if kind == "field":
                values[target] = raw
            elif kind == "category":
                if raw:
                    share = _to_float(raw, header, row_no)
                    categories[target] = share / 100.0 if share > 1 else share
            elif kind == "categories":
                category_text = raw

        if empty_row:
            continue
        if category_text:
            categories.update(_parse_category_text(category_text, row_no))
        if not categories:
            categories = {"General": 1.0}

        kwargs: Dict[str, Any] = {}
        for field_name in TEXT_FIELDS:
            kwargs[field_name] = values.get(field_name, "")
        if not kwargs["name"]:
            kwargs["name"] = f"store_{row_no - 1}"

        for field_name in NUMERIC_FIELDS:
            raw = values.get(field_name, "")
            if raw == "":
                if field_name in REQUIRED_NUMERIC:
                    raise ValueError(f"Row {row_no}: required column '{field_name}' is empty")
                value = DEFAULT_VALUES[field_name]
            else:
                value = _to_float(raw, field_name, row_no)
                if field_name in RATE_FIELDS and value > 1:
                    value /= 100.0
            kwargs[field_name] = value

        projects.append(Project(categories=categories, **kwargs))

    return projects
