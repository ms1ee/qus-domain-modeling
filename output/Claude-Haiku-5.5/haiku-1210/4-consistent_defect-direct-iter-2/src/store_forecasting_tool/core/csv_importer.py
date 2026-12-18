"""Bulk import of projects from CSV files based on src/data/template.csv."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from .project_models import Project, parse_category_text, parse_number, to_ratio
from .validation import validate_project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

FIELD_ALIASES = {
    "name": ["name", "project_name", "store_name", "store", "project"],
    "city": ["city"],
    "area": ["area", "region", "district"],
    "business_circle_type": [
        "business_circle_type",
        "business_circle",
        "business_district_type",
        "business_district",
        "district_type",
        "circle_type",
    ],
    "longitude": ["longitude", "lng", "lon"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "avg_price", "unit_price"],
    "daily_customers": ["daily_customers", "daily_exposure", "daily_traffic", "exposure"],
    "conversion_rate": ["conversion_rate", "order_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "monthly_labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "monthly_marketing"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment"],
}
TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
RATE_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}
CATEGORY_TEXT_ALIASES = ("categories", "category_composition", "category_mix")
CATEGORY_SUFFIXES = ("_ratio", "_proportion", "_share", "_pct", "_percent")


def _normalize_header(header: object) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _get(row: Dict[str, str], aliases: List[str]) -> str:
    for alias in aliases:
        value = row.get(alias, "").strip()
        if value:
            return value
    return ""


def _category_columns(headers: List[str]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for header in headers:
        for prefix in ("category_", "cat_"):
            if header.startswith(prefix):
                name = header[len(prefix):]
                for suffix in CATEGORY_SUFFIXES:
                    if name.endswith(suffix):
                        name = name[: -len(suffix)]
                        break
                name = name.strip("_")
                if name:
                    mapping[name.replace("_", " ")] = header
                break
    return mapping


def _build_project(row: Dict[str, str], category_columns: Dict[str, str], messages: List[str], label: str) -> Optional[Project]:
    name = _get(row, FIELD_ALIASES["name"])
    if not name:
        messages.append(f"{label} skipped: project name is missing.")
        return None

    values: Dict[str, object] = {"name": name}
    for field in TEXT_FIELDS[1:]:
        values[field] = _get(row, FIELD_ALIASES[field])

    for field in (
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
    ):
        raw = _get(row, FIELD_ALIASES[field])
        if not raw:
            values[field] = 0.0
            messages.append(f"{label} {field} is missing; defaulted to 0.")
            continue
        try:
            values[field] = to_ratio(raw) if field in RATE_FIELDS else parse_number(raw)
        except ValueError:
            messages.append(f"{label} {field} is not a number ({raw!r}); defaulted to 0.")
            values[field] = 0.0

    categories: Dict[str, float] = {}
    text_categories = _get(row, list(CATEGORY_TEXT_ALIASES))
    if text_categories:
        try:
            categories = parse_category_text(text_categories)
        except ValueError as exc:
            messages.append(f"{label} categories ignored: {exc}")
    if not categories:
        for category, header in category_columns.items():
            raw = row.get(header, "").strip()
            if raw:
                try:
                    categories[category] = to_ratio(raw)
                except ValueError:
                    messages.append(f"{label} category '{category}' is not a number; ignored.")
    values["categories"] = categories

    return Project(**values)


def import_projects_from_csv(path: Optional[Union[str, Path]] = None) -> Tuple[List[Project], List[str]]:
    """Import projects from CSV.

    Returns (projects, messages). Rows with errors are skipped and reported in messages.
    """
    csv_path = Path(path) if path is not None else TEMPLATE_PATH
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    headers = [_normalize_header(column) for column in frame.columns]
    category_columns = _category_columns(headers)

    projects: List[Project] = []
    messages: List[str] = []
    for line_no, record in enumerate(frame.to_dict(orient="records"), start=2):
        row = {_normalize_header(key): str(value) for key, value in record.items()}
        label = f"Row {line_no}"
        try:
            project = _build_project(row, category_columns, messages, label)
        except (ValueError, TypeError) as exc:
            messages.append(f"{label} skipped: {exc}")
            continue
        if project is None:
            continue
        errors, warnings = validate_project(project)
        if errors:
            messages.append(f"{label} ({project.name}) skipped: " + "; ".join(errors))
            continue
        if warnings:
            messages.append(f"{label} ({project.name}) warnings: " + "; ".join(warnings))
        projects.append(project)
    return projects, messages
