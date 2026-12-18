"""Bulk import of projects from CSV (template: src/data/template.csv).

Columns are matched by normalized header name (case-insensitive, spaces and
hyphens become underscores, parenthesised units are ignored). Aliases are
listed in HEADER_ALIASES. Category proportions may be given either as a single
``categories`` column (JSON object or "name:0.5;name2:0.5") or as one column
per category named ``category_<name>``.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Dict, List, Tuple

from .project_models import PROJECT_FIELD_ORDER, RATIO_FIELDS, Project
from .validation import check_field_value, validate_project

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

HEADER_ALIASES: Dict[str, str] = {
    "name": "name",
    "project_name": "name",
    "store_name": "name",
    "store": "name",
    "city": "city",
    "area": "area",
    "region": "area",
    "district": "area",
    "business_circle_type": "business_circle_type",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "business_circle": "business_circle_type",
    "circle_type": "business_circle_type",
    "longitude": "longitude",
    "lng": "longitude",
    "lon": "longitude",
    "latitude": "latitude",
    "lat": "latitude",
    "avg_item_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "average_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "daily_customers": "daily_customers",
    "daily_exposure": "daily_customers",
    "daily_traffic": "daily_customers",
    "conversion_rate": "conversion_rate",
    "order_conversion_rate": "conversion_rate",
    "ingredient_cost_ratio": "ingredient_cost_ratio",
    "ingredient_ratio": "ingredient_cost_ratio",
    "ingredient_cost": "ingredient_cost_ratio",
    "packaging_cost_ratio": "packaging_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "packaging_cost": "packaging_cost_ratio",
    "monthly_rent": "monthly_rent",
    "rent": "monthly_rent",
    "monthly_labor_cost": "monthly_labor_cost",
    "labor_cost": "monthly_labor_cost",
    "labour_cost": "monthly_labor_cost",
    "monthly_labor": "monthly_labor_cost",
    "monthly_marketing_cost": "monthly_marketing_cost",
    "marketing_cost": "monthly_marketing_cost",
    "promotion_cost": "monthly_marketing_cost",
    "monthly_marketing": "monthly_marketing_cost",
    "commission_rate": "commission_rate",
    "commission": "commission_rate",
    "platform_fee_rate": "platform_fee_rate",
    "platform_fee": "platform_fee_rate",
    "initial_investment": "initial_investment",
    "investment": "initial_investment",
}

CATEGORY_PREFIXES = ("category_", "cat_")
CATEGORY_SUFFIXES = ("_ratio", "_share", "_proportion", "_percent", "_pct")
CATEGORIES_COLUMN = "categories"


def normalize_header(header: str) -> str:
    text = re.sub(r"\(.*?\)|\[.*?\]", "", str(header)).strip().lower()
    text = re.sub(r"[\s\-/]+", "_", text)
    return text.strip("_")


def _classify_header(raw: str):
    key = normalize_header(raw)
    if key in HEADER_ALIASES:
        return ("field", HEADER_ALIASES[key])
    if key == CATEGORIES_COLUMN:
        return ("categories", None)
    for prefix in CATEGORY_PREFIXES:
        if key.startswith(prefix):
            name = key[len(prefix):]
            for suffix in CATEGORY_SUFFIXES:
                if name.endswith(suffix):
                    name = name[: -len(suffix)]
            if name:
                return ("category", name)
    return None


def parse_number(raw) -> float:
    """Parse a number; a trailing '%' divides by 100; thousands separators are ignored."""
    text = str(raw).strip().replace(",", "")
    if text == "":
        raise ValueError("empty value")
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    value = float(text)
    return value / 100.0 if is_percent else value


def _parse_field(field: str, raw: str) -> float:
    try:
        value = parse_number(raw)
    except ValueError:
        raise ValueError(f"'{field}' value {raw!r} is not a number")
    if field in RATIO_FIELDS and 1.0 < value <= 100.0:
        value /= 100.0
    msg = check_field_value(field, value)
    if msg:
        raise ValueError(msg)
    return value


def _parse_ratio_value(raw: str) -> float:
    try:
        value = parse_number(raw)
    except ValueError:
        raise ValueError(f"category share {raw!r} is not a number")
    if 1.0 < value <= 100.0:
        value /= 100.0
    return value


def _parse_categories_text(text: str) -> Dict[str, float]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    if isinstance(data, dict):
        return {str(k): _parse_ratio_value(str(v)) for k, v in data.items()}
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", text):
        if not part.strip():
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2:
            raise ValueError(f"cannot parse category entry {part!r}")
        result[pieces[0].strip()] = _parse_ratio_value(pieces[1])
    return result


def _normalize_category_scale(categories: Dict[str, float]) -> Dict[str, float]:
    total = sum(categories.values())
    if 1.01 < total <= 100.5:
        return {k: v / 100.0 for k, v in categories.items()}
    return categories


def _row_to_project(row: Dict[str, str], mapping) -> Project:
    values: Dict[str, object] = {}
    categories: Dict[str, float] = {}
    categories_text = None
    for column, (kind, target) in mapping.items():
        raw = row.get(column)
        if raw is None or str(raw).strip() == "":
            continue
        raw = str(raw).strip()
        if kind == "field":
            values[target] = raw if target in TEXT_FIELDS else _parse_field(target, raw)
        elif kind == "category":
            categories[target] = _parse_ratio_value(raw)
        elif kind == "categories":
            categories_text = raw
    if categories_text:
        categories.update(_parse_categories_text(categories_text))

    expected = [f for f in PROJECT_FIELD_ORDER if f != "categories"]
    missing = [f for f in expected if f not in values]
    if missing:
        raise ValueError("missing value(s): " + ", ".join(missing))
    if not categories:
        raise ValueError("no category proportions found")
    categories = _normalize_category_scale(categories)
    return Project(categories=categories, **{f: values[f] for f in expected})


def import_projects_from_csv(csv_path) -> Tuple[List[Project], List[str]]:
    """Import projects from CSV.

    Returns (valid_projects, messages). Messages contain row-level errors
    (rows skipped) and warnings (rows kept).
    """
    path = Path(csv_path)
    projects: List[Project] = []
    messages: List[str] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            return [], ["CSV file has no header row."]
        mapping = {}
        for raw_header in reader.fieldnames:
            classified = _classify_header(raw_header)
            if classified is not None:
                mapping[raw_header] = classified
        for line_no, row in enumerate(reader, start=2):
            if not any((value or "").strip() for value in row.values() if value is not None):
                continue
            try:
                project = _row_to_project(row, mapping)
            except ValueError as exc:
                messages.append(f"ERROR line {line_no}: {exc}")
                continue
            errors, warnings = validate_project(project)
            if errors:
                messages.append(f"ERROR line {line_no} ({project.name}): " + "; ".join(errors))
                continue
            for warning in warnings:
                messages.append(f"WARNING line {line_no} ({project.name}): {warning}")
            projects.append(project)
    return projects, messages
