"""Bulk CSV import of projects, using src/data/template.csv as the reference template."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    Project,
)
from .validation import validate_project

SRC_DIR = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = SRC_DIR / "data" / "template.csv"

CATEGORY_PREFIXES = ("category_", "cat_")

FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name", "store", "project"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_circle",
        "circle_type",
        "business_district_type",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "exposure", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "conversion"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity": ("price_elasticity", "elasticity"),
    "category_influence_factor": ("category_influence_factor",),
}

REQUIRED_FIELDS = ("name", "avg_item_price", "daily_customers", "conversion_rate")

NUMERIC_FIELDS = (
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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)

DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 0.0,
    "daily_customers": 0.0,
    "conversion_rate": 0.0,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.18,
    "initial_investment": 0.0,
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}


def _normalize_header(header: str) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _parse_number(text: str, field_name: str) -> Optional[float]:
    raw = str(text).strip()
    if raw == "" or raw.lower() in ("nan", "none", "null"):
        return None
    is_percent = raw.endswith("%")
    cleaned = raw.rstrip("%").replace(",", "").strip()
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"field '{field_name}' value '{raw}' is not a number") from exc
    if is_percent:
        value /= 100.0
    elif field_name in RATIO_FIELDS and value > 1.0:
        value /= 100.0
    return value


def _parse_categories(
    row: pd.Series,
    values: Dict[str, str],
    category_columns: Sequence[Tuple[str, str]],
) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for normalized, original in category_columns:
        raw = str(row[original]).strip()
        if raw == "":
            continue
        name = normalized
        for prefix in CATEGORY_PREFIXES:
            if normalized.startswith(prefix):
                name = normalized[len(prefix):]
                break
        value = _parse_number(raw, "category")
        if value is not None:
            categories[name] = value
    if not categories and values.get("categories"):
        from .validation import parse_category_text

        categories = parse_category_text(values["categories"])
    if categories and sum(categories.values()) > 1.5:
        categories = {k: v / 100.0 for k, v in categories.items()}
    return categories


def _row_to_project(
    row: pd.Series,
    column_map: Dict[str, str],
    category_columns: Sequence[Tuple[str, str]],
) -> Project:
    values: Dict[str, str] = {
        field_name: str(row[column]).strip() for field_name, column in column_map.items()
    }
    name = values.get("name", "")
    if not name:
        raise ValueError("missing store name")

    kwargs: Dict[str, Any] = {
        "name": name,
        "city": values.get("city", ""),
        "area": values.get("area", ""),
        "business_circle_type": values.get("business_circle_type") or "community",
    }
    for field_name in NUMERIC_FIELDS:
        number = _parse_number(values.get(field_name, ""), field_name)
        if number is None:
            if field_name in REQUIRED_FIELDS:
                raise ValueError(f"missing required field '{field_name}'")
            number = DEFAULTS[field_name]
        kwargs[field_name] = number

    kwargs["categories"] = _parse_categories(row, values, category_columns)
    project = Project(**kwargs)

    errors, _ = validate_project(project)
    if errors:
        raise ValueError("; ".join(errors))
    return project


def read_projects_from_csv(
    path: Optional[Union[str, Path]] = None,
) -> Tuple[List[Project], List[str]]:
    """Read projects from a CSV file.

    Columns are matched case-insensitively against the Project field names and their
    common aliases. Category columns are named ``category_<name>`` (or ``cat_<name>``),
    or a single ``categories`` column may hold ``name:ratio;name:ratio`` text.

    Returns (projects, errors) where errors describes skipped rows.
    """
    csv_path = Path(path) if path else TEMPLATE_PATH
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    normalized_to_original = {_normalize_header(col): col for col in frame.columns}

    column_map: Dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in normalized_to_original:
                column_map[field_name] = normalized_to_original[alias]
                break

    category_columns = [
        (normalized, original)
        for normalized, original in normalized_to_original.items()
        if normalized.startswith(CATEGORY_PREFIXES)
    ]
    if "categories" in normalized_to_original:
        column_map["categories"] = normalized_to_original["categories"]

    projects: List[Project] = []
    errors: List[str] = []
    for index, row in frame.iterrows():
        row_number = int(index) + 2
        try:
            projects.append(_row_to_project(row, column_map, category_columns))
        except ValueError as exc:
            errors.append(f"row {row_number}: {exc}")
    return projects, errors


def extract_key_metrics(project: Project) -> Dict[str, Any]:
    """Compute the key metrics of a project for quick review after import."""
    from ..analysis.cost_analyzer import analyze_costs_and_profits
    from ..analysis.prediction_engine import predict_daily_orders

    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    return {
        "name": project.name,
        "predicted_daily_orders": results["predicted_daily_orders"],
        "avg_item_price": results["avg_item_price"],
        "gross_profit_margin": results["gross_profit_margin"],
        "net_profit": results["net_profit"],
        "payback_period_months": results["payback_period_months"],
    }
