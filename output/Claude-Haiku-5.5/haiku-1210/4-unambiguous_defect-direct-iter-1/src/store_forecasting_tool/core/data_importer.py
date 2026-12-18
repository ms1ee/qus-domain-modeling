"""Bulk CSV import of project records using src/data/template.csv as the template."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_DEPRECIATION_MONTHS,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    RATIO_FIELDS,
    STRING_FIELDS,
    TEMPLATE_CSV,
    Project,
    normalize_category_ratios,
    parse_category_text,
)

KEY_METRICS = (
    "predicted_daily_orders",
    "avg_item_price",
    "gross_profit_margin",
    "net_profit",
    "payback_period_months",
)

REQUIRED_COLUMNS = ("name", "avg_item_price", "daily_customers")

COLUMN_ALIASES = {
    "project_name": "name",
    "store_name": "name",
    "store": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "lat": "latitude",
    "price": "avg_item_price",
    "avg_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_customer": "daily_customers",
    "conversion": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labour_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
    "subsidy_rate": "platform_subsidy_rate",
    "elasticity": "price_elasticity",
}

# None means the column is required for the row to be valid.
NUMERIC_DEFAULTS: dict[str, float | None] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": None,
    "daily_customers": None,
    "conversion_rate": 0.35,
    "ingredient_cost_ratio": 0.33,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    "depreciation_months": float(DEFAULT_DEPRECIATION_MONTHS),
}


def _normalize_column(name: Any) -> str:
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-]+", "_", text)
    return text


def _read_frame(path: Path) -> pd.DataFrame:
    frame: pd.DataFrame | None = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
    if frame is None:
        raise ValueError(f"cannot decode CSV file {path}")
    frame.columns = [_normalize_column(c) for c in frame.columns]
    return frame


def _parse_number(raw: Any) -> float | None:
    text = "" if raw is None else str(raw).strip().replace(",", "")
    if text == "" or text.lower() in ("nan", "none", "null"):
        return None
    try:
        if text.endswith("%"):
            return float(text[:-1]) / 100.0
        return float(text)
    except ValueError as exc:
        raise ValueError(f"invalid number '{text}'") from exc


def _record_to_project(record: dict[str, Any]) -> Project:
    values: dict[str, str] = {}
    categories: dict[str, float] = {}

    for column, raw in record.items():
        text = "" if raw is None else str(raw).strip()
        if column.startswith("category_"):
            number = _parse_number(text)
            if number is not None:
                categories[column[len("category_"):]] = number
        elif column == "categories":
            if text:
                categories.update(parse_category_text(text))
        else:
            values[COLUMN_ALIASES.get(column, column)] = text

    for required in REQUIRED_COLUMNS:
        if not values.get(required):
            raise ValueError(f"missing value for '{required}'")

    kwargs: dict[str, Any] = {}
    for name in STRING_FIELDS:
        kwargs[name] = values.get(name, "")

    for name, default in NUMERIC_DEFAULTS.items():
        number = _parse_number(values.get(name, ""))
        if number is None:
            if default is None:
                raise ValueError(f"missing value for '{name}'")
            number = default
        if name in RATIO_FIELDS and 1.0 < number <= 100.0:
            number /= 100.0
        kwargs[name] = number

    kwargs["depreciation_months"] = int(kwargs["depreciation_months"])
    if not categories:
        categories = {"main": 1.0}
    kwargs["categories"] = normalize_category_ratios(categories)
    return Project(**kwargs)


def import_projects_from_csv(path: str | Path | None = None) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Returns (valid projects, error messages for skipped rows).
    """
    csv_path = Path(path) if path else TEMPLATE_CSV
    frame = _read_frame(csv_path)
    projects: list[Project] = []
    errors: list[str] = []
    for line_no, record in enumerate(frame.to_dict("records"), start=2):
        if all(not str(value).strip() for value in record.values()):
            continue
        try:
            project = _record_to_project(record)
            project.validate()
            projects.append(project)
        except ValueError as exc:
            errors.append(f"Line {line_no}: {exc}")
    return projects, errors


def extract_key_metrics(project: Project) -> dict[str, Any]:
    """Run the forecast and cost model and return the key metrics for a project."""
    from ..analysis.cost_analyzer import analyze_costs_and_profits
    from ..analysis.prediction_engine import predict_daily_orders

    prediction = predict_daily_orders(project)
    result = analyze_costs_and_profits(project, prediction)
    return {key: result[key] for key in KEY_METRICS}
