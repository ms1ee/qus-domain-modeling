"""Bulk import of projects from CSV using src/data/template.csv as the template.

Column names are matched case-insensitively against known aliases. Category
proportions may be given either as columns named ``category_<name>`` (or
``cat_<name>``) or as a single ``categories`` column such as
``staple:0.5;snack:0.3;drink:0.2``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd

from .project_io import TEMPLATE_PATH
from .project_models import Project

ALIASES: Dict[str, List[str]] = {
    "name": ["name", "project_name", "store_name", "store", "project"],
    "city": ["city"],
    "area": ["area", "region", "district"],
    "business_circle_type": [
        "business_circle_type", "business_district_type", "circle_type",
        "business_type", "district_type",
    ],
    "longitude": ["longitude", "lng", "lon"],
    "latitude": ["latitude", "lat"],
    "categories": ["categories", "category_composition"],
    "avg_item_price": ["avg_item_price", "average_item_price", "avg_price", "unit_price"],
    "daily_customers": ["daily_customers", "daily_exposure", "exposure", "daily_traffic", "passenger_flow"],
    "conversion_rate": ["conversion_rate", "in_store_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "marketing"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment"],
}

DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "conversion_rate": 0.30,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
}

REQUIRED_FIELDS = ("avg_item_price", "daily_customers")
RATIO_FIELDS = {
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate",
}
CATEGORY_PREFIXES = ("category_", "cat_")


def _normalize_header(header: str) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _to_float(raw: Any, default: Optional[float] = None) -> Optional[float]:
    text = "" if raw is None else str(raw).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return default
    is_pct = text.endswith("%")
    if is_pct:
        text = text[:-1]
    text = text.replace(",", "")
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"cannot parse numeric value '{raw}'") from exc
    return value / 100.0 if is_pct else value


def _to_ratio(raw: Any, default: Optional[float] = None) -> Optional[float]:
    value = _to_float(raw, default)
    if value is not None and value > 1.0:
        value = value / 100.0
    return value


def _parse_category_text(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in text.replace("|", ";").split(";"):
        part = part.strip()
        if not part:
            continue
        sep = ":" if ":" in part else "="
        if sep not in part:
            raise ValueError(f"invalid category entry '{part}'")
        key, value = part.split(sep, 1)
        ratio = _to_ratio(value, 0.0) or 0.0
        if ratio > 0:
            result[key.strip()] = ratio
    return result


def _build_column_map(columns: List[str]) -> Tuple[Dict[str, str], Dict[str, str]]:
    normalized = {_normalize_header(c): c for c in columns}
    mapping: Dict[str, str] = {}
    for field_name, aliases in ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[field_name] = normalized[alias]
                break
    category_columns: Dict[str, str] = {}
    for norm, original in normalized.items():
        for prefix in CATEGORY_PREFIXES:
            if norm.startswith(prefix) and len(norm) > len(prefix):
                category_columns[norm[len(prefix):]] = original
                break
    return mapping, category_columns


def _row_to_project(row: Dict[str, Any], mapping: Dict[str, str],
                    category_columns: Dict[str, str], row_no: int) -> Project:
    def get(field_name: str) -> Any:
        col = mapping.get(field_name)
        return row.get(col) if col is not None else None

    for field_name in REQUIRED_FIELDS:
        if _to_float(get(field_name)) is None:
            raise ValueError(f"row {row_no}: required field '{field_name}' is missing")

    name = str(get("name") or "").strip() or f"Store_{row_no}"

    categories: Dict[str, float] = {}
    if "categories" in mapping and str(get("categories") or "").strip():
        categories.update(_parse_category_text(str(get("categories"))))
    for cat_name, col in category_columns.items():
        ratio = _to_ratio(row.get(col), 0.0) or 0.0
        if ratio > 0:
            categories[cat_name] = ratio
    if not categories:
        categories = {"general": 1.0}

    values: Dict[str, float] = {}
    for field_name, default in DEFAULTS.items():
        raw = get(field_name)
        if field_name in RATIO_FIELDS:
            values[field_name] = _to_ratio(raw, default)
        else:
            values[field_name] = _to_float(raw, default)
    values["avg_item_price"] = _to_float(get("avg_item_price"))
    values["daily_customers"] = _to_float(get("daily_customers"))

    return Project(
        name=name,
        city=str(get("city") or "").strip(),
        area=str(get("area") or "").strip(),
        business_circle_type=str(get("business_circle_type") or "").strip(),
        categories=categories,
        **values,
    )


def import_projects_with_report(path: Optional[Union[str, Path]] = None
                                ) -> Tuple[List[Project], List[str]]:
    """Import projects from CSV. Returns (projects, row-level error messages)."""
    csv_path = Path(path) if path else TEMPLATE_PATH
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [str(c).strip() for c in df.columns]
    mapping, category_columns = _build_column_map(list(df.columns))
    if "avg_item_price" not in mapping or "daily_customers" not in mapping:
        raise ValueError("CSV must contain avg_item_price and daily_customers columns")

    projects: List[Project] = []
    errors: List[str] = []
    for idx, row in enumerate(df.to_dict(orient="records"), start=2):
        try:
            projects.append(_row_to_project(row, mapping, category_columns, idx))
        except (ValueError, TypeError) as exc:
            errors.append(f"row {idx}: {exc}")
    return projects, errors


def import_projects_from_csv(path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import projects from CSV, skipping rows that cannot be parsed."""
    projects, _ = import_projects_with_report(path)
    return projects
