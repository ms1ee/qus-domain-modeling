"""Bulk CSV import of store projects, using src/data/template.csv as the template."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Dict, List, Tuple

from ..config import (DEFAULT_CATEGORY_INFLUENCE, DEFAULT_PRICE_ELASTICITY,
                      DEFAULT_SUBSIDY_RATE, TEMPLATE_CSV)
from .project_models import Project
from .validation import validate_project

REQUIRED_FIELDS = (
    "name", "longitude", "latitude", "avg_item_price", "daily_customers",
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "monthly_rent", "monthly_labor_cost",
)

OPTIONAL_DEFAULTS = {
    "city": "",
    "area": "",
    "business_circle_type": "",
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence": DEFAULT_CATEGORY_INFLUENCE,
}

ALIASES = {
    "region": "area",
    "district_type": "business_circle_type",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "store": "name",
    "store_name": "name",
    "unit_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "customers_per_day": "daily_customers",
    "daily_customer_flow": "daily_customers",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "investment": "initial_investment",
}


def _normalise_header(header: str) -> str:
    return re.sub(r"[\s\-/]+", "_", header.strip().lower())


def _parse_categories(row: Dict[str, str]) -> Dict[str, float]:
    """Categories come from a 'categories' column (JSON or name:ratio;...) and/or
    'category_<name>' columns. Percent values (>1) are converted to fractions."""
    categories: Dict[str, float] = {}
    raw = row.get("categories", "")
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                categories.update({str(k): float(v) for k, v in parsed.items()})
        except json.JSONDecodeError:
            for part in re.split(r"[;|]", raw):
                if ":" in part:
                    key, value = part.split(":", 1)
                    if key.strip():
                        categories[key.strip()] = float(value)
    for key, value in row.items():
        if key.startswith("category_") and value:
            categories[key[len("category_"):]] = float(value)
    if categories and any(v > 1.0 for v in categories.values()):
        categories = {k: v / 100.0 for k, v in categories.items()}
    return categories


def import_projects(csv_path=None) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns (projects, messages). Messages describe skipped rows and warnings.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    projects: List[Project] = []
    messages: List[str] = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row")
        for line_no, raw_row in enumerate(reader, start=2):
            row = {}
            for key, value in raw_row.items():
                if key is None:
                    continue
                row[_normalise_header(key)] = (value or "").strip()
            for alias, target in ALIASES.items():
                if row.get(alias) and not row.get(target):
                    row[target] = row[alias]
            missing = [f for f in REQUIRED_FIELDS if not row.get(f)]
            if missing:
                messages.append(f"Row {line_no}: missing {', '.join(missing)}")
                continue
            try:
                kwargs = {f: row[f] for f in REQUIRED_FIELDS}
                for field_name, default in OPTIONAL_DEFAULTS.items():
                    kwargs[field_name] = row[field_name] if row.get(field_name) else default
                kwargs["categories"] = _parse_categories(row)
                if not kwargs["categories"]:
                    messages.append(f"Row {line_no}: no category proportions found")
                    continue
                project = Project(
                    name=kwargs.pop("name"),
                    city=kwargs.pop("city"),
                    area=kwargs.pop("area"),
                    business_circle_type=kwargs.pop("business_circle_type"),
                    longitude=kwargs.pop("longitude"),
                    latitude=kwargs.pop("latitude"),
                    categories=kwargs.pop("categories"),
                    avg_item_price=kwargs.pop("avg_item_price"),
                    daily_customers=kwargs.pop("daily_customers"),
                    conversion_rate=kwargs.pop("conversion_rate"),
                    ingredient_cost_ratio=kwargs.pop("ingredient_cost_ratio"),
                    packaging_cost_ratio=kwargs.pop("packaging_cost_ratio"),
                    monthly_rent=kwargs.pop("monthly_rent"),
                    monthly_labor_cost=kwargs.pop("monthly_labor_cost"),
                    monthly_marketing_cost=kwargs.pop("monthly_marketing_cost"),
                    commission_rate=kwargs.pop("commission_rate"),
                    platform_fee_rate=kwargs.pop("platform_fee_rate"),
                    initial_investment=kwargs.pop("initial_investment"),
                    subsidy_rate=kwargs.pop("subsidy_rate"),
                    price_elasticity=kwargs.pop("price_elasticity"),
                    category_influence=kwargs.pop("category_influence"),
                )
            except ValueError as exc:
                messages.append(f"Row {line_no}: invalid value ({exc})")
                continue
            errors, warnings = validate_project(project)
            messages.extend(f"Row {line_no}: {e}" for e in errors)
            messages.extend(f"Row {line_no} (warning): {w}" for w in warnings)
            if errors:
                continue
            projects.append(project)
    return projects, messages
