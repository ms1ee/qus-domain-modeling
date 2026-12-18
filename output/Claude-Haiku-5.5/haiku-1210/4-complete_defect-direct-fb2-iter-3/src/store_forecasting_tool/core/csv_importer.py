"""Bulk CSV import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from ..core.project_models import Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

TEXT_FIELDS = ("city", "area", "business_circle_type")

NUMERIC_DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 30.0,
    "daily_customers": 300.0,
    "conversion_rate": 0.4,
    "ingredient_cost_ratio": 0.3,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 15000.0,
    "monthly_labor_cost": 30000.0,
    "monthly_marketing_cost": 3000.0,
    "commission_rate": 0.18,
    "platform_fee_rate": 0.03,
    "initial_investment": 300000.0,
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}

TEXT_DEFAULTS: Dict[str, str] = {
    "city": "",
    "area": "",
    "business_circle_type": "residential",
}

RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
    "category_ratio",
}

ALIASES: Dict[str, List[str]] = {
    "name": ["store_name", "store"],
    "area": ["region"],
    "business_circle_type": ["business_district_type", "circle_type"],
    "avg_item_price": ["average_item_price", "avg_price"],
    "daily_customers": ["daily_customer_count"],
    "ingredient_cost_ratio": ["ingredient_ratio"],
    "packaging_cost_ratio": ["packaging_ratio"],
    "monthly_rent": ["rent"],
    "monthly_labor_cost": ["labor_cost", "monthly_labor"],
    "monthly_marketing_cost": ["marketing_cost"],
}


def _normalize_column(column: str) -> str:
    return str(column).strip().lower().replace(" ", "_").replace("-", "_")


def _lookup(values: Dict[str, str], field_name: str) -> Optional[str]:
    for candidate in [field_name] + ALIASES.get(field_name, []):
        raw = values.get(candidate, "")
        if raw not in ("", None):
            return raw
    return None


def _to_number(raw: Optional[str], default: float, field_name: str) -> float:
    if raw is None:
        return default
    text = str(raw).strip().replace(",", "")
    is_percent = text.endswith("%")
    text = text.rstrip("%").strip()
    try:
        value = float(text)
    except ValueError:
        return default
    if value != value:  # NaN guard
        return default
    if is_percent:
        value /= 100.0
    if field_name in RATIO_FIELDS and value > 1.0:
        value /= 100.0
    return value


def _parse_category_text(text: str) -> Dict[str, float]:
    """Parse 'main:0.6;drink:0.4' style category text."""
    categories: Dict[str, float] = {}
    for item in text.replace(",", ";").split(";"):
        if ":" not in item:
            continue
        name, value = item.split(":", 1)
        ratio = _to_number(value, 0.0, "category_ratio")
        if name.strip() and ratio > 0:
            categories[name.strip()] = ratio
    return categories


def _row_to_project(values: Dict[str, str], category_columns: List[str], row_no: int) -> Project:
    kwargs: Dict[str, Any] = {"name": _lookup(values, "name") or f"store_{row_no}"}
    for field_name in TEXT_FIELDS:
        kwargs[field_name] = _lookup(values, field_name) or TEXT_DEFAULTS[field_name]
    for field_name, default in NUMERIC_DEFAULTS.items():
        kwargs[field_name] = _to_number(_lookup(values, field_name), default, field_name)

    categories: Dict[str, float] = {}
    for column in category_columns:
        parts = column.split("_", 1)
        if len(parts) < 2 or not parts[1]:
            continue
        ratio = _to_number(values.get(column), 0.0, "category_ratio")
        if ratio > 0:
            categories[parts[1]] = ratio
    if not categories:
        text = _lookup(values, "categories")
        if text:
            categories = _parse_category_text(text)
    if not categories:
        categories = {"main": 1.0}

    total = sum(categories.values())
    if total > 0:
        categories = {key: value / total for key, value in categories.items()}
    kwargs["categories"] = categories
    return Project(**kwargs)


def import_projects_from_csv(path: Any = TEMPLATE_PATH) -> List[Project]:
    """Import projects from a CSV file, extracting key metrics per row."""
    csv_path = Path(path)
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_column(column) for column in frame.columns]
    category_columns = [
        column for column in frame.columns if column.startswith(("category_", "cat_"))
    ]

    projects: List[Project] = []
    for index, row in frame.iterrows():
        values = {column: str(row[column]).strip() for column in frame.columns}
        if not any(values.values()):
            continue
        projects.append(_row_to_project(values, category_columns, int(index) + 1))
    return projects


def extract_key_metrics(project: Project) -> Dict[str, Any]:
    """Return the key metrics highlighted after an import."""
    main_category = max(project.categories, key=project.categories.get)
    return {
        "name": project.name,
        "city": project.city,
        "business_circle_type": project.business_circle_type,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "initial_investment": project.initial_investment,
        "category_count": len(project.categories),
        "main_category": main_category,
    }
