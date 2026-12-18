"""Bulk import of store projects from CSV files (template: src/data/template.csv)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd

from .project_models import Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

COLUMN_ALIASES: Dict[str, str] = {
    "store_name": "name",
    "store": "name",
    "shop_name": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lat": "latitude",
    "lng": "longitude",
    "lon": "longitude",
    "long": "longitude",
    "avg_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_traffic": "daily_customers",
    "conversion": "conversion_rate",
    "in_store_conversion_rate": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labor": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "marketing": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
}

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

NUMERIC_DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 25.0,
    "daily_customers": 1000.0,
    "conversion_rate": 0.15,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 60000.0,
    "monthly_marketing_cost": 8000.0,
    "commission_rate": 0.02,
    "platform_fee_rate": 0.05,
    "initial_investment": 800000.0,
}

DEFAULT_CATEGORIES: Dict[str, float] = {"Main dishes": 0.5, "Sides": 0.3, "Beverages": 0.2}


def _normalize_column(name: Any) -> str:
    text = re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")
    return COLUMN_ALIASES.get(text, text)


def _parse_number(text: Any, default: float) -> float:
    raw = str(text).strip().replace(",", "")
    if raw == "":
        return default
    is_percent = raw.endswith("%")
    raw = raw.rstrip("%")
    try:
        value = float(raw)
    except ValueError:
        return default
    return value / 100.0 if is_percent else value


def _parse_categories(row: Dict[str, Any]) -> Dict[str, float]:
    raw = str(row.get("categories", "")).strip()
    result: Dict[str, float] = {}
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                result = {str(k): float(v) for k, v in parsed.items()}
        except (ValueError, TypeError):
            for part in raw.split(";"):
                if ":" in part or "=" in part:
                    sep = ":" if ":" in part else "="
                    name, value = part.split(sep, 1)
                    try:
                        result[name.strip()] = float(value)
                    except ValueError:
                        continue
    if not result:
        for key, value in row.items():
            if str(key).startswith("category_"):
                try:
                    result[str(key)[len("category_"):].replace("_", " ").title()] = float(value)
                except (TypeError, ValueError):
                    continue
    if not result:
        result = dict(DEFAULT_CATEGORIES)
    return result


def template_columns(csv_path: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the column names defined by the import template."""
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"Template file not found: {path}")
    frame = pd.read_csv(path, nrows=0, encoding="utf-8-sig")
    return [str(c) for c in frame.columns]


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import one project per CSV row. Defaults to the template file src/data/template.csv."""
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_column(c) for c in frame.columns]

    projects: List[Project] = []
    for index, series in frame.iterrows():
        row: Dict[str, Any] = {}
        for key, value in series.items():
            row.setdefault(str(key), value)
        name = str(row.get("name", "")).strip() or f"Store_{index + 1}"
        city = str(row.get("city", "")).strip() or "Unknown"
        area = str(row.get("area", "")).strip() or "Unknown"
        btype = str(row.get("business_circle_type", "")).strip() or "community"
        numbers = {
            field: _parse_number(row.get(field, ""), default)
            for field, default in NUMERIC_DEFAULTS.items()
        }
        for field in RATIO_FIELDS:
            if numbers[field] > 1.0:
                numbers[field] = numbers[field] / 100.0
        project = Project(
            name=name,
            city=city,
            area=area,
            business_circle_type=btype,
            categories=_parse_categories(row),
            **numbers,
        )
        projects.append(project)
    return projects


def extract_key_metrics(project: Project) -> Dict[str, Any]:
    """Extract the key metrics shown after an import."""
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
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
    }
