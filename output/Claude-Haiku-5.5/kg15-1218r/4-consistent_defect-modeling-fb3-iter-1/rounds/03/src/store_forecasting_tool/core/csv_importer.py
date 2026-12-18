"""Bulk import of store projects from CSV files using the template layout."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd

from .paths import TEMPLATE_PATH
from .project_models import NUMERIC_FIELDS, RATIO_FIELDS, Project

PathLike = Union[str, Path]

# Canonical project field -> accepted header names (after normalisation).
FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "store_name", "project_name", "store", "store_id"],
    "city": ["city"],
    "area": ["area", "region"],
    "business_circle_type": ["business_circle_type", "business_district_type",
                             "business_district", "circle_type", "district_type"],
    "longitude": ["longitude", "lng", "lon"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "unit_price",
                       "avg_price", "customer_unit_price"],
    "daily_customers": ["daily_customers", "daily_exposure", "daily_traffic",
                        "exposure_customers", "passenger_flow"],
    "conversion_rate": ["conversion_rate", "order_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "ingredient_cost"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio", "packaging_cost"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "monthly_labor", "labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost",
                               "promotion_cost", "monthly_marketing", "marketing"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee", "delivery_fee_rate"],
    "initial_investment": ["initial_investment", "investment", "capital_investment"],
}

CATEGORY_COLUMN_ALIASES = ("categories", "category_composition")
CATEGORY_PREFIXES = ("category_", "cat_")


def _normalize_header(header: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _parse_number(text: Any, field_name: str) -> Optional[float]:
    raw = "" if text is None else str(text).strip().replace(",", "")
    if raw == "" or raw.lower() in ("nan", "none"):
        return None
    is_percent = raw.endswith("%")
    if is_percent:
        raw = raw[:-1].strip()
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"'{text}' is not a valid number for {field_name}") from exc
    if is_percent:
        value /= 100.0
    if field_name in RATIO_FIELDS and 1.0 < value <= 100.0:
        value /= 100.0
    return value


def _parse_categories(text: Any) -> Dict[str, float]:
    raw = "" if text is None else str(text).strip()
    if not raw or raw.lower() == "nan":
        return {}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            result = {}
            for key, value in data.items():
                ratio = _parse_number(value, "category")
                if ratio is not None:
                    result[str(key).strip()] = ratio
            return result
    except json.JSONDecodeError:
        pass
    result: Dict[str, float] = {}
    for part in re.split(r"[;,]", raw):
        if ":" in part or "=" in part:
            key, value = re.split(r"[:=]", part, maxsplit=1)
            ratio = _parse_number(value, "category")
            if key.strip() and ratio is not None:
                result[key.strip()] = ratio
    return result


def import_csv_projects(csv_path: PathLike = TEMPLATE_PATH) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns a tuple ``(projects, warnings)``. Rows that cannot be parsed are
    skipped and described in ``warnings``.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    normalized = {_normalize_header(col): col for col in df.columns}

    column_map: Dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                column_map[field_name] = normalized[alias]
                break

    categories_column = None
    for alias in CATEGORY_COLUMN_ALIASES:
        if alias in normalized:
            categories_column = normalized[alias]
            break
    prefix_columns = [(orig, norm[len(prefix):])
                      for norm, orig in normalized.items()
                      for prefix in CATEGORY_PREFIXES
                      if norm.startswith(prefix) and len(norm) > len(prefix)]

    projects: List[Project] = []
    warnings: List[str] = []
    for index, record in enumerate(df.to_dict(orient="records")):
        row_no = index + 2  # header is line 1
        try:
            kwargs: Dict[str, Any] = {}
            for field_name, column in column_map.items():
                raw = record.get(column, "")
                if field_name in NUMERIC_FIELDS:
                    value = _parse_number(raw, field_name)
                    if value is not None:
                        kwargs[field_name] = value
                else:
                    text = str(raw).strip()
                    if text:
                        kwargs[field_name] = text

            categories: Dict[str, float] = {}
            if categories_column is not None:
                categories.update(_parse_categories(record.get(categories_column, "")))
            for column, cname in prefix_columns:
                value = _parse_number(record.get(column, ""), "category")
                if value is not None and value > 0:
                    categories[cname] = value
            if categories:
                kwargs["categories"] = categories

            if not kwargs:
                continue  # empty row
            kwargs.setdefault("name", f"Store {index + 1}")
            projects.append(Project(**kwargs))
        except ValueError as exc:
            warnings.append(f"Row {row_no}: {exc}; row skipped.")
    return projects, warnings


def import_template() -> Tuple[List[Project], List[str]]:
    """Import the projects contained in ``src/data/template.csv``."""
    return import_csv_projects(TEMPLATE_PATH)


def extract_key_metrics(project: Project) -> Dict[str, Any]:
    """Extract the key metrics of an imported project for display."""
    fixed_base = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    return {
        "name": project.name,
        "city": project.city,
        "area": project.area,
        "business_circle_type": project.business_circle_type,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "monthly_fixed_cost_base": fixed_base,
        "initial_investment": project.initial_investment,
        "category_count": len(project.categories),
    }
