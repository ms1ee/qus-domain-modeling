"""Bulk project import from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import (
    NUMERIC_FIELDS,
    PARAMETER_ORDER,
    RATIO_FIELDS,
    TEMPLATE_CSV_PATH,
    TEXT_FIELDS,
    Project,
)
from .validation import validate_project

# Extra header aliases (compacted form -> canonical field name).
_EXTRA_ALIASES = {
    "region": "area",
    "district": "area",
    "businessdistricttype": "business_circle_type",
    "businesscircle": "business_circle_type",
    "businesscircletype": "business_circle_type",
    "storename": "name",
    "store": "name",
    "shopname": "name",
    "ingredientratio": "ingredient_cost_ratio",
    "packagingratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "laborcost": "monthly_labor_cost",
    "marketingcost": "monthly_marketing_cost",
    "investment": "initial_investment",
    "dailycustomerflow": "daily_customers",
    "exposure": "daily_customers",
    "dailyexposure": "daily_customers",
    "price": "avg_item_price",
    "averageprice": "avg_item_price",
    "averageitemprice": "avg_item_price",
    "conversion": "conversion_rate",
    "commission": "commission_rate",
    "platformfee": "platform_fee_rate",
    "lng": "longitude",
    "lon": "longitude",
    "lat": "latitude",
    "subsidyrate": "platform_subsidy_rate",
}


def _compact(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


_CANONICAL = {_compact(field): field for field in PARAMETER_ORDER}
_CANONICAL["platformsubsidyrate"] = "platform_subsidy_rate"
_CANONICAL.update(_EXTRA_ALIASES)


def normalize_header(header: Any) -> str:
    """Normalize a CSV header: lowercase, underscores instead of spaces/hyphens/punctuation."""
    text = str(header).replace("\ufeff", "").strip().lower()
    text = re.sub(r"[\s\-\./]+", "_", text)
    text = re.sub(r"[^a-z0-9_]", "", text)
    return text.strip("_")


def _canonical_key(normalized: str) -> str:
    if normalized.startswith("category_") or normalized.startswith("category"):
        return normalized
    return _CANONICAL.get(_compact(normalized), normalized)


def parse_number(value: Any, default: float = 0.0) -> float:
    """Parse a number; accepts thousands separators and trailing percent signs."""
    if value is None:
        return default
    text = str(value).strip().replace(",", "")
    if text == "" or text.lower() in ("nan", "none", "null", "-"):
        return default
    is_percent = text.endswith("%")
    text = text.rstrip("%").strip()
    try:
        number = float(text)
    except ValueError:
        return default
    return number / 100.0 if is_percent else number


def parse_ratio(value: Any, default: float = 0.0) -> float:
    """Parse a ratio; values above 1 are interpreted as percentages (35 -> 0.35)."""
    number = parse_number(value, default)
    if number > 1.0:
        number /= 100.0
    return number


def extract_categories(row: dict[str, Any]) -> dict[str, float]:
    """Extract category composition from 'category_<name>' columns or a 'categories' column."""
    categories: dict[str, float] = {}
    for key, value in row.items():
        if key.startswith("category_"):
            ratio = parse_ratio(value)
            if ratio > 0:
                categories[key[len("category_"):]] = ratio
    raw = str(row.get("categories", "") or "").strip()
    if not categories and raw:
        try:
            data = json.loads(raw)
            categories = {str(k): parse_ratio(v) for k, v in data.items()}
        except (ValueError, AttributeError):
            for item in re.split(r"[;|]", raw):
                if ":" in item:
                    name, value = item.split(":", 1)
                    categories[name.strip()] = parse_ratio(value)
    return categories


def row_to_project(record: dict[str, Any], index: int) -> Project:
    """Convert one normalized CSV record (canonical keys) into a Project."""
    row = record
    kwargs: dict[str, Any] = {}
    for field in TEXT_FIELDS:
        kwargs[field] = str(row.get(field, "") or "").strip()
    if not kwargs["name"]:
        kwargs["name"] = f"store_{index + 1}"
    for field in NUMERIC_FIELDS:
        if field in RATIO_FIELDS:
            kwargs[field] = parse_ratio(row.get(field))
        else:
            kwargs[field] = parse_number(row.get(field))
    kwargs["categories"] = extract_categories(row)
    project = Project(**kwargs)
    if "platform_subsidy_rate" in row and str(row["platform_subsidy_rate"]).strip():
        project.platform_subsidy_rate = parse_ratio(row["platform_subsidy_rate"])
    return project


def load_projects_from_csv(path: str | Path | None = None) -> list[Project]:
    """Read a CSV file and return one Project per non-empty row."""
    csv_path = Path(path) if path else TEMPLATE_CSV_PATH
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    original_columns = list(frame.columns)
    keys = [_canonical_key(normalize_header(column)) for column in original_columns]
    projects: list[Project] = []
    for index, values in enumerate(frame.itertuples(index=False, name=None)):
        record: dict[str, Any] = {}
        for key, value in zip(keys, values):
            if key:
                record[key] = value
        if not any(str(v).strip() for v in record.values()):
            continue
        projects.append(row_to_project(record, len(projects)))
    return projects


def extract_key_metrics(project: Project) -> dict[str, Any]:
    """Key metrics extracted automatically from an imported project."""
    errors, warnings = validate_project(project)
    return {
        "name": project.name,
        "city": project.city,
        "area": project.area,
        "business_circle_type": project.business_circle_type,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "monthly_fixed_costs": project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
        "category_count": len(project.categories),
        "error_count": len(errors),
        "warning_count": len(warnings),
    }
