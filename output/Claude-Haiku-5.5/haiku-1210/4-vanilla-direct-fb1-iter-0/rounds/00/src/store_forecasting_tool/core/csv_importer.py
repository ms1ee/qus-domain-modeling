"""Bulk CSV import of project records; src/data/template.csv is the reference template.

Column matching is case-insensitive and tolerant of spaces/hyphens. Recognised columns:
  name, city, area (region), business_circle_type, longitude, latitude,
  avg_item_price, daily_customers, conversion_rate, ingredient_cost_ratio,
  packaging_cost_ratio, monthly_rent, monthly_labor_cost, monthly_marketing_cost,
  commission_rate, platform_fee_rate, initial_investment
Category composition may be given as:
  category_<name> columns (e.g. category_main_dish), or a 'categories' column holding
  'Main Dish:50;Drink:30' or a JSON object.
Optional settings columns: platform_subsidy_rate, price_elasticity, category_influence_factor.
Percent values (e.g. '35%') and values above 1 for ratio fields are converted to fractions.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .project_models import TEMPLATE_CSV_PATH, Project, normalize_key

RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}

NUMERIC_FIELDS = {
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
}

TEXT_FIELDS = {"name", "city", "area", "business_circle_type"}

SETTING_FIELDS = {"platform_subsidy_rate", "price_elasticity", "category_influence_factor"}

ALIASES = {
    "region": "area",
    "district": "area",
    "business_district": "business_circle_type",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lng": "longitude",
    "lon": "longitude",
    "lat": "latitude",
    "price": "avg_item_price",
    "average_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "daily_customer_flow": "daily_customers",
    "customer_flow": "daily_customers",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labour_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
}

CATEGORY_PREFIXES = ("category_", "cat_")


def _parse_number(text: Any) -> Optional[float]:
    if text is None:
        return None
    s = str(text).strip()
    if not s:
        return None
    is_pct = s.endswith("%")
    s = s.rstrip("%").replace(",", "").strip()
    try:
        value = float(s)
    except ValueError:
        return None
    return value / 100.0 if is_pct else value


def _parse_categories_text(text: Any) -> Dict[str, float]:
    s = str(text or "").strip()
    if not s:
        return {}
    if s.startswith("{"):
        try:
            return {str(k): float(v) for k, v in json.loads(s).items()}
        except (ValueError, TypeError):
            return {}
    result: Dict[str, float] = {}
    for part in re.split(r"[;,|]", s):
        if ":" in part:
            key, value = part.split(":", 1)
        elif "=" in part:
            key, value = part.split("=", 1)
        else:
            continue
        number = _parse_number(value)
        if key.strip() and number is not None:
            result[key.strip()] = number
    return result


def _row_to_project(row: Dict[str, Any]) -> Optional[Project]:
    values: Dict[str, Any] = {}
    categories: Dict[str, float] = {}
    settings: Dict[str, float] = {}

    for raw_key, raw_value in row.items():
        if not raw_key:
            continue
        key = ALIASES.get(raw_key, raw_key)
        if key in SETTING_FIELDS:
            number = _parse_number(raw_value)
            if number is not None:
                settings[key] = number
        elif key.startswith(CATEGORY_PREFIXES):
            prefix = next(p for p in CATEGORY_PREFIXES if key.startswith(p))
            cat_name = key[len(prefix):].replace("_", " ").strip()
            number = _parse_number(raw_value)
            if cat_name and number is not None and number > 0:
                categories[cat_name] = number
        elif key == "categories":
            categories.update(_parse_categories_text(raw_value))
        elif key in TEXT_FIELDS:
            values[key] = str(raw_value or "").strip()
        elif key in NUMERIC_FIELDS:
            number = _parse_number(raw_value)
            if number is not None:
                if key in RATIO_FIELDS and number > 1:
                    number /= 100.0
                values[key] = number

    name = values.get("name", "")
    if not name:
        return None

    project = Project(
        name=name,
        city=values.get("city", ""),
        area=values.get("area", ""),
        business_circle_type=values.get("business_circle_type") or "other",
        longitude=values.get("longitude", 0.0),
        latitude=values.get("latitude", 0.0),
        categories=categories,
        avg_item_price=values.get("avg_item_price", 30.0),
        daily_customers=values.get("daily_customers", 0.0),
        conversion_rate=values.get("conversion_rate", 0.0),
        ingredient_cost_ratio=values.get("ingredient_cost_ratio", 0.0),
        packaging_cost_ratio=values.get("packaging_cost_ratio", 0.0),
        monthly_rent=values.get("monthly_rent", 0.0),
        monthly_labor_cost=values.get("monthly_labor_cost", 0.0),
        monthly_marketing_cost=values.get("monthly_marketing_cost", 0.0),
        commission_rate=values.get("commission_rate", 0.0),
        platform_fee_rate=values.get("platform_fee_rate", 0.0),
        initial_investment=values.get("initial_investment", 0.0),
    )
    for field, number in settings.items():
        setattr(project, field, number)
    return project


def import_projects_from_csv(csv_path: Any = None) -> List[Project]:
    """Read project records from a CSV file (default: src/data/template.csv)."""
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    projects: List[Project] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            return projects
        header_map = {h: normalize_key(h) for h in reader.fieldnames if h is not None}
        for raw in reader:
            row = {
                header_map.get(k, ""): v
                for k, v in raw.items()
                if k is not None
            }
            project = _row_to_project(row)
            if project is not None:
                projects.append(project)
    return projects
