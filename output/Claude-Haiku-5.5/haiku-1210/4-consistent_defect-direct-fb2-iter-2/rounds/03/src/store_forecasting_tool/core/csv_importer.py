"""Bulk import of projects from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .defaults import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_CSV_CONVERSION_RATE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    DEPRECIATION_MONTHS,
    RATE_FIELDS,
)
from .project_io import DATA_DIR
from .project_models import NUMERIC_FIELDS, STRING_FIELDS, Project

TEMPLATE_PATH = DATA_DIR / "template.csv"
TEXT_FIELDS = frozenset(STRING_FIELDS)

ALIASES = {
    "store_name": "name",
    "store": "name",
    "project_name": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "circle_type": "business_circle_type",
    "lng": "longitude",
    "lon": "longitude",
    "lat": "latitude",
    "average_item_price": "avg_item_price",
    "item_price": "avg_item_price",
    "avg_price": "avg_item_price",
    "daily_traffic": "daily_customers",
    "traffic": "daily_customers",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "monthly_labor": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
    "subsidy": "subsidy_rate",
    "elasticity": "price_elasticity",
    "category_influence": "category_influence_factor",
}
for _field in STRING_FIELDS + tuple(NUMERIC_FIELDS):
    ALIASES.setdefault(_field, _field)

DEFAULTS_FOR_MISSING: Dict[str, float] = {
    "conversion_rate": DEFAULT_CSV_CONVERSION_RATE,
    "packaging_cost_ratio": 0.04,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE,
}


def _normalize_header(header: Any) -> str:
    text = str(header).strip().lower()
    text = re.sub(r"[\s\-/]+", "_", text)
    return text.replace("(", "").replace(")", "")


def _map_column(header: Any) -> Optional[Tuple[str, str]]:
    """Map a CSV header to ('text'|'number'|'category', key), or None."""
    original = str(header).strip()
    normalized = _normalize_header(header)
    for prefix in ("category_", "cat_"):
        if normalized.startswith(prefix) and len(normalized) > len(prefix):
            return ("category", original[len(prefix):].strip())
    target = ALIASES.get(normalized)
    if target is None:
        return None
    if target in TEXT_FIELDS:
        return ("text", target)
    return ("number", target)


def _to_number(text: str, is_rate: bool) -> Optional[float]:
    cleaned = str(text).strip().replace(",", "")
    if cleaned == "":
        return None
    percent = cleaned.endswith("%")
    if percent:
        cleaned = cleaned[:-1].strip()
    value = float(cleaned)
    if percent:
        return value / 100.0
    if is_rate and 1.0 < value <= 100.0:
        return value / 100.0
    return value


def import_projects_from_csv(path: Optional[Any] = None) -> List[Project]:
    """Import projects from a CSV file. Defaults to the template file."""
    csv_path = Path(path) if path is not None else TEMPLATE_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")

    mapping: Dict[str, Tuple[str, str]] = {}
    for column in frame.columns:
        target = _map_column(column)
        if target is not None:
            mapping[column] = target

    projects: List[Project] = []
    for row_number, row in enumerate(frame.to_dict(orient="records"), start=2):
        found: Dict[str, Any] = {}
        categories: Dict[str, float] = {}
        for column, (kind, key) in mapping.items():
            raw = str(row.get(column, "") or "").strip()
            if kind == "text":
                if raw:
                    found[key] = raw
                continue
            try:
                value = _to_number(raw, is_rate=(kind == "category") or key in RATE_FIELDS)
            except ValueError as exc:
                raise ValueError(
                    f"Row {row_number}, column '{column}': invalid value {raw!r}") from exc
            if value is None:
                continue
            if kind == "category":
                categories[key] = value
            else:
                found[key] = value

        if not found and not categories:
            continue

        kwargs: Dict[str, Any] = {
            "name": str(found.get("name", f"store_{row_number - 1}")),
            "city": str(found.get("city", "")),
            "area": str(found.get("area", "")),
            "business_circle_type": str(found.get("business_circle_type", "")),
            "categories": categories,
        }
        for key in NUMERIC_FIELDS:
            kwargs[key] = float(found.get(key, DEFAULTS_FOR_MISSING.get(key, 0.0)))
        projects.append(Project(**kwargs))
    return projects


def extract_key_metrics(project: Project) -> Dict[str, Any]:
    """Extract key input metrics from a project for summary display."""
    variable_ratio = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                      + project.commission_rate + project.platform_fee_rate)
    dominant = max(project.categories.items(), key=lambda kv: kv[1])[0] \
        if project.categories else "n/a"
    return {
        "category_count": len(project.categories),
        "dominant_category": dominant,
        "variable_cost_ratio": variable_ratio,
        "gross_margin_before_labor_and_rent": 1.0 - project.ingredient_cost_ratio
        - project.packaging_cost_ratio,
        "monthly_fixed_cost_input": project.monthly_rent + project.monthly_labor_cost
        + project.monthly_marketing_cost,
        "monthly_depreciation": max(project.initial_investment, 0.0) / DEPRECIATION_MONTHS,
        "subsidized_unit_price": project.avg_item_price * (1.0 - project.subsidy_rate),
    }
