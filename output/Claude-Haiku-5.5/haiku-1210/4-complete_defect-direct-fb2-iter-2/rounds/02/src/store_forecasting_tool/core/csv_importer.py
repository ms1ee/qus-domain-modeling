"""Bulk CSV import of projects, using src/data/template.csv as the reference template."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .project_io import TEMPLATE_PATH
from .project_models import Project

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "project_name", "store_name", "store", "project"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "circle_type",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "categories": ("categories", "category_composition"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "exposure", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "in_store_conversion"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "subsidy_rate": ("subsidy_rate", "platform_subsidy_rate"),
    "price_elasticity": ("price_elasticity", "price_elasticity_coefficient", "elasticity"),
    "category_influence_factor": ("category_influence_factor",),
    "depreciation_years": ("depreciation_years",),
}

DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 0.0,
    "daily_customers": 0.0,
    "conversion_rate": 0.40,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
    "depreciation_years": 5.0,
}

REQUIRED_FIELDS = ("name", "avg_item_price", "daily_customers")
RATE_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
}
TEXT_DEFAULTS = {"city": "", "area": "", "business_circle_type": "mixed"}


def _normalize_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _parse_number(raw: Any) -> Optional[float]:
    if raw is None:
        return None
    if isinstance(raw, float) and math.isnan(raw):
        return None
    text = str(raw).strip()
    if text == "":
        return None
    is_percent = text.endswith("%")
    cleaned = re.sub(r"[%,\u00a5\uffe5\u5143\s]", "", text)
    try:
        value = float(cleaned)
    except ValueError:
        raise ValueError(f"cannot parse number from '{text}'")
    return value / 100.0 if is_percent else value


def _get(row: Dict[str, Any], mapping: Dict[str, str], field_name: str) -> Any:
    column = mapping.get(field_name)
    return row.get(column) if column is not None else None


def _parse_categories(row: Dict[str, Any], columns: List[str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for column in columns:
        if column.startswith("category_") and column != "category_influence_factor":
            value = _parse_number(row.get(column))
            if value is not None and value > 0:
                categories[column[len("category_"):]] = value

    raw = row.get("categories")
    if not categories and raw is not None and str(raw).strip():
        text = str(raw).strip()
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                categories = {str(k): float(v) for k, v in parsed.items()}
        except (ValueError, TypeError):
            for part in re.split(r"[;|]", text):
                if ":" in part:
                    key, value = part.split(":", 1)
                    number = _parse_number(value)
                    if key.strip() and number is not None:
                        categories[key.strip()] = number

    if not categories:
        return {"general": 1.0}
    total = sum(categories.values())
    if total > 0:
        categories = {k: v / total for k, v in categories.items()}
    return categories


def import_projects_from_csv(csv_path: Optional[str] = None) -> List[Project]:
    """Import projects from a CSV file (defaults to src/data/template.csv).

    Column headers are matched case-insensitively against the project field names
    and common aliases. Category composition is read from ``category_<name>``
    columns or from a ``categories`` column (JSON or ``A:0.5;B:0.5`` format).
    Rows without a store name are skipped.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [_normalize_header(col) for col in df.columns]
    columns = list(df.columns)

    mapping: Dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in columns:
                mapping[field_name] = alias
                break

    missing = [field_name for field_name in REQUIRED_FIELDS if field_name not in mapping]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    projects: List[Project] = []
    for row_number, row in enumerate(df.to_dict("records"), start=2):
        name = str(_get(row, mapping, "name") or "").strip()
        if not name:
            continue

        kwargs: Dict[str, Any] = {"name": name}
        for field_name, default in TEXT_DEFAULTS.items():
            raw_text = _get(row, mapping, field_name)
            text = str(raw_text).strip() if raw_text is not None else ""
            kwargs[field_name] = text or default

        for field_name, default in DEFAULTS.items():
            try:
                number = _parse_number(_get(row, mapping, field_name))
            except ValueError as exc:
                raise ValueError(f"row {row_number}, column {field_name}: {exc}") from exc
            if number is None:
                if field_name in REQUIRED_FIELDS:
                    raise ValueError(f"row {row_number}: missing value for {field_name}")
                number = default
            if field_name in RATE_FIELDS and number > 1:
                number = number / 100.0
            kwargs[field_name] = number

        kwargs["categories"] = _parse_categories(row, columns)
        projects.append(Project(**kwargs))

    return projects
