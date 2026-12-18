"""Bulk import of projects from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from .project_io import TEMPLATE_CSV
from .project_models import Project, parse_category_text

# Canonical field -> accepted header aliases (after normalisation to lower_snake_case).
FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region", "district_region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "customer_unit_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "daily_passenger_flow", "daily_traffic", "exposure"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

REQUIRED_FIELDS = (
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
)

NUMERIC_IMPORT_FIELDS = tuple(
    key for key in FIELD_ALIASES if key not in ("name", "city", "area", "business_circle_type")
)

RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}


def _normalize_header(text: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(text).strip().lower())


def _parse_number(raw: str, field: str, row_number: int) -> float:
    text = raw.strip()
    is_percent = text.endswith("%")
    cleaned = text.rstrip("%").strip()
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"row {row_number}: field '{field}' has non-numeric value {raw!r}") from exc
    if is_percent:
        value /= 100.0
    elif field in RATIO_FIELDS and 1.0 < value <= 100.0:
        # Ratios written as whole percentages (e.g. 35) are converted to fractions.
        value /= 100.0
    return value


def _resolve_columns(headers: List[str]) -> Tuple[Dict[str, str], Dict[str, str]]:
    normalized = {_normalize_header(h): h for h in headers}
    mapping: Dict[str, str] = {}
    for canonical, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[canonical] = normalized[alias]
                break
    missing = [field for field in REQUIRED_FIELDS if field not in mapping]
    if missing:
        raise ValueError("CSV is missing required columns: " + ", ".join(missing))
    return mapping, normalized


def _category_columns(normalized: Dict[str, str]) -> Tuple[Dict[str, str], Optional[str]]:
    category_cols: Dict[str, str] = {}
    for key, original in normalized.items():
        for prefix in ("category_", "cat_"):
            if key.startswith(prefix) and len(key) > len(prefix):
                category_cols[key[len(prefix):]] = original
                break
    categories_col = normalized.get("categories")
    return category_cols, categories_col


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import projects from a CSV file.

    Columns are matched by the Project field names (or the aliases in FIELD_ALIASES).
    Category ratios are read from ``category_<name>`` columns and/or a ``categories``
    column (e.g. ``main:0.5;side:0.2;drink:0.3`` or JSON). Ratios given as whole
    percentages are normalised automatically. Defaults to src/data/template.csv.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    mapping, normalized = _resolve_columns([str(c) for c in frame.columns])
    category_cols, categories_col = _category_columns(normalized)

    projects: List[Project] = []
    for index, record in enumerate(frame.to_dict(orient="records"), start=1):
        row = {str(k): ("" if v is None else str(v).strip()) for k, v in record.items()}
        if not any(row.values()):
            continue

        kwargs: Dict[str, object] = {}
        for canonical, column in mapping.items():
            raw = row.get(column, "")
            if canonical in NUMERIC_IMPORT_FIELDS:
                if raw == "":
                    if canonical in REQUIRED_FIELDS:
                        raise ValueError(f"row {index + 1}: required field '{canonical}' is empty")
                    continue
                kwargs[canonical] = _parse_number(raw, canonical, index + 1)
            else:
                if raw:
                    kwargs[canonical] = raw

        categories: Dict[str, float] = {}
        if categories_col and row.get(categories_col, ""):
            categories.update(parse_category_text(row[categories_col]))
        for key, column in category_cols.items():
            raw = row.get(column, "")
            if raw:
                categories[key] = _parse_number(raw, "category", index + 1)
        kwargs["categories"] = categories
        kwargs.setdefault("name", f"store_{index}")

        projects.append(Project(**kwargs))  # type: ignore[arg-type]
    return projects


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Return the key metrics of an imported project for quick review."""
    return {
        "daily_customers": project.daily_customers,
        "avg_item_price": project.avg_item_price,
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "initial_investment": project.initial_investment,
    }
