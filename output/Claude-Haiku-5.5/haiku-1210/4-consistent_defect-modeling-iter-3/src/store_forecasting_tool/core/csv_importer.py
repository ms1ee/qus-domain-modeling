"""Bulk import of projects from CSV, using src/data/template.csv as the template."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from ..paths import TEMPLATE_PATH
from .project_models import Project, normalize_categories, parse_categories, parse_cost_tiers
from .validation import validate_project

HEADER_ALIASES: Dict[str, str] = {
    "store_name": "name",
    "project_name": "name",
    "region": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "price": "avg_item_price",
    "customers": "daily_customers",
    "daily_traffic": "daily_customers",
}

OPTIONAL_DEFAULTS: Dict[str, float] = {
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}


def _normalise_header(header: str) -> str:
    key = str(header).strip().lower().replace(" ", "_").replace("-", "_")
    return HEADER_ALIASES.get(key, key)


def _to_float(raw: str, field: str) -> float:
    text = raw.strip()
    is_percent = text.endswith("%")
    try:
        value = float(text.rstrip("%"))
    except ValueError:
        raise ValueError(f"'{field}' must be a number, got '{raw}'") from None
    return value / 100.0 if is_percent else value


def _row_to_project(row: Dict[str, Any]) -> Project:
    def text(field: str) -> str:
        value = str(row.get(field, "")).strip()
        if not value:
            raise ValueError(f"missing value for '{field}'")
        return value

    def number(field: str) -> float:
        raw = str(row.get(field, "")).strip()
        if not raw:
            raise ValueError(f"missing value for '{field}'")
        return _to_float(raw, field)

    categories_text = str(row.get("categories", "")).strip()
    if categories_text:
        categories = parse_categories(categories_text)
    else:
        raw_categories: Dict[str, float] = {}
        for key, value in row.items():
            if key.startswith("category_") and str(value).strip():
                raw_categories[key[len("category_"):]] = _to_float(str(value), key)
        categories = normalize_categories(raw_categories)

    project = Project(
        name=text("name"),
        city=text("city"),
        area=text("area"),
        business_circle_type=text("business_circle_type"),
        longitude=number("longitude"),
        latitude=number("latitude"),
        categories=categories,
        avg_item_price=number("avg_item_price"),
        daily_customers=number("daily_customers"),
        conversion_rate=number("conversion_rate"),
        ingredient_cost_ratio=number("ingredient_cost_ratio"),
        packaging_cost_ratio=number("packaging_cost_ratio"),
        monthly_rent=number("monthly_rent"),
        monthly_labor_cost=number("monthly_labor_cost"),
        monthly_marketing_cost=number("monthly_marketing_cost"),
        commission_rate=number("commission_rate"),
        platform_fee_rate=number("platform_fee_rate"),
        initial_investment=number("initial_investment"),
    )

    for field, default in OPTIONAL_DEFAULTS.items():
        raw = str(row.get(field, "")).strip()
        setattr(project, field, _to_float(raw, field) if raw else default)

    tiers_text = str(row.get("cost_tiers", "")).strip()
    if tiers_text:
        project.cost_tiers = parse_cost_tiers(tiers_text)
    return project


def import_projects_from_csv(path: Optional[Path | str] = None) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns ``(projects, errors)``; rows that fail parsing or validation are
    reported in ``errors`` and skipped.
    """
    csv_path = Path(path) if path else TEMPLATE_PATH
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalise_header(column) for column in frame.columns]

    projects: List[Project] = []
    errors: List[str] = []
    for line_no, row in enumerate(frame.to_dict(orient="records"), start=2):
        try:
            project = _row_to_project(row)
        except ValueError as exc:
            errors.append(f"Row {line_no}: {exc}")
            continue
        row_errors, _ = validate_project(project)
        if row_errors:
            errors.append(f"Row {line_no}: " + "; ".join(row_errors))
            continue
        projects.append(project)
    return projects, errors


def extract_key_metrics(project: Project) -> Dict[str, Any]:
    """Extract the key metrics shown to the user after an import."""
    return {
        "name": project.name,
        "city": project.city,
        "area": project.area,
        "business_circle_type": project.business_circle_type,
        "daily_customers": project.daily_customers,
        "avg_item_price": project.avg_item_price,
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
        "category_count": len(project.categories),
        "category_structure": dict(project.categories),
    }
