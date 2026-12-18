"""Bulk import of store projects from CSV, using src/data/template.csv as the template."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from .project_models import Project, to_fraction
from .project_storage import DATA_DIR

TEMPLATE_PATH = DATA_DIR / "template.csv"

_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("name", "store_name", "project_name"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_district",
        "district_type",
    ),
    "longitude": ("longitude", "lon", "lng"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_traffic", "daily_passenger_flow"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

_REQUIRED_NUMERIC = (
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
)


def _normalise_key(key: object) -> str:
    return str(key).strip().lower().replace(" ", "_").replace("-", "_")


def _lookup(data: Dict[str, str], field: str) -> Optional[str]:
    for alias in _ALIASES.get(field, (field,)):
        if alias in data and data[alias] != "":
            return data[alias]
    return None


def _parse_number(text: str, field: str, row_no: int) -> float:
    raw = str(text).strip()
    is_percent = raw.endswith("%")
    cleaned = raw.rstrip("%").replace(",", "").strip()
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"Row {row_no}: '{field}' must be numeric, got {text!r}") from exc
    return value / 100.0 if is_percent else value


def _parse_categories(text: str, row_no: int) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for item in re.split(r"[;|,]", text):
        if not item.strip():
            continue
        parts = re.split(r"[:=]", item, maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"Row {row_no}: category entry {item!r} must look like 'name:ratio'")
        name = parts[0].strip()
        categories[name] = to_fraction(_parse_number(parts[1], f"category {name}", row_no))
    return categories


def _row_to_project(data: Dict[str, str], row_no: int) -> Project:
    name = _lookup(data, "name") or f"store_row_{row_no}"

    texts = {}
    for field in ("city", "area", "business_circle_type"):
        texts[field] = _lookup(data, field) or ""

    numbers: Dict[str, float] = {}
    for field in _REQUIRED_NUMERIC:
        raw = _lookup(data, field)
        if raw is None:
            raise ValueError(f"Row {row_no}: missing required column for '{field}'")
        numbers[field] = _parse_number(raw, field, row_no)

    categories: Dict[str, float] = {}
    if data.get("categories"):
        categories = _parse_categories(data["categories"], row_no)
    else:
        for key, value in data.items():
            if key.startswith("category_") or key.startswith("cat_"):
                cat_name = key.split("_", 1)[1]
                if value.strip():
                    categories[cat_name] = to_fraction(
                        _parse_number(value, f"category {cat_name}", row_no)
                    )
    if not categories:
        raise ValueError(f"Row {row_no}: no category proportions found")

    return Project(
        name=name,
        city=texts["city"],
        area=texts["area"],
        business_circle_type=texts["business_circle_type"],
        longitude=numbers["longitude"],
        latitude=numbers["latitude"],
        categories=categories,
        avg_item_price=numbers["avg_item_price"],
        daily_customers=numbers["daily_customers"],
        conversion_rate=numbers["conversion_rate"],
        ingredient_cost_ratio=numbers["ingredient_cost_ratio"],
        packaging_cost_ratio=numbers["packaging_cost_ratio"],
        monthly_rent=numbers["monthly_rent"],
        monthly_labor_cost=numbers["monthly_labor_cost"],
        monthly_marketing_cost=numbers["monthly_marketing_cost"],
        commission_rate=numbers["commission_rate"],
        platform_fee_rate=numbers["platform_fee_rate"],
        initial_investment=numbers["initial_investment"],
    )


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import one project per CSV row. Defaults to the template file src/data/template.csv."""
    path = Path(csv_path) if csv_path is not None else TEMPLATE_PATH
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalise_key(column) for column in frame.columns]

    projects: List[Project] = []
    for index, row in frame.iterrows():
        data = {str(key): str(value).strip() for key, value in row.items()}
        if not any(data.values()):
            continue
        projects.append(_row_to_project(data, int(index) + 2))
    return projects
