"""Bulk CSV import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

import dataclasses
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from ..analysis.cost_analyzer import analyze_costs_and_profits
from ..analysis.prediction_engine import predict_daily_orders
from .project_models import Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

CATEGORY_PREFIX = "category_"
CATEGORIES_COLUMN = "categories"
_NON_CSV_FIELDS = {"categories", "category_influence_factors"}
_TEXT_FIELDS = {"name", "city", "area", "business_circle_type"}

_FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("store_name", "shop_name", "project_name"),
    "city": ("city_name",),
    "area": ("region", "district"),
    "business_circle_type": ("business_district_type", "business_district", "circle_type"),
    "longitude": ("lng", "lon"),
    "latitude": ("lat",),
    "avg_item_price": ("average_item_price", "unit_price", "customer_unit_price"),
    "daily_customers": ("daily_exposure", "daily_traffic"),
    "conversion_rate": ("in_store_conversion_rate", "conversion"),
    "ingredient_cost_ratio": ("ingredient_ratio",),
    "packaging_cost_ratio": ("packaging_ratio",),
    "monthly_rent": ("rent",),
    "monthly_labor_cost": ("labor_cost", "labor"),
    "monthly_marketing_cost": ("marketing_cost", "marketing"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee",),
    "initial_investment": ("investment",),
    "platform_subsidy_rate": ("subsidy_rate",),
    "price_elasticity": ("elasticity",),
}


def _normalise_header(header: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return str(value).strip() == ""


def _parse_number(raw: Any) -> float:
    text = str(raw).strip().replace(",", "")
    if text.endswith("%"):
        return float(text[:-1]) / 100.0
    return float(text)


def _parse_categories(raw: Any) -> Dict[str, float]:
    if _is_blank(raw):
        return {}
    text = str(raw).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    if isinstance(data, dict):
        return {str(k): float(v) for k, v in data.items()}
    result: Dict[str, float] = {}
    for part in re.split(r"[;|,]", text):
        if not part.strip():
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2:
            raise ValueError(f"cannot parse category entry '{part.strip()}'")
        result[pieces[0].strip()] = _parse_number(pieces[1])
    return result


def _find_column(columns: List[str], field_name: str) -> Optional[str]:
    for candidate in (field_name, *_FIELD_ALIASES.get(field_name, ())):
        if candidate in columns:
            return candidate
    return None


def _category_name(column: str) -> str:
    name = column[len(CATEGORY_PREFIX):]
    return re.sub(r"_(ratio|proportion|share)$", "", name)


def _row_to_project(row: pd.Series, field_columns: Dict[str, str], category_columns: List[str]) -> Optional[Project]:
    kwargs: Dict[str, Any] = {}
    for field_name, column in field_columns.items():
        raw = row[column]
        if field_name in _TEXT_FIELDS:
            kwargs[field_name] = "" if _is_blank(raw) else str(raw).strip()
        else:
            if _is_blank(raw):
                continue
            kwargs[field_name] = _parse_number(raw)

    if not kwargs.get("name"):
        return None

    categories: Dict[str, float] = {}
    for column in category_columns:
        raw = row[column]
        if column == CATEGORIES_COLUMN:
            categories.update(_parse_categories(raw))
        elif not _is_blank(raw):
            categories[_category_name(column)] = _parse_number(raw)
    kwargs["categories"] = categories

    try:
        return Project(**kwargs)
    except TypeError as exc:
        raise ValueError(str(exc)) from exc


def import_projects_from_csv(csv_path: Any = TEMPLATE_PATH) -> List[Project]:
    """Import store projects from a CSV file that follows the template columns."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalise_header(c) for c in frame.columns]
    columns = list(frame.columns)

    field_columns: Dict[str, str] = {}
    missing: List[str] = []
    for f in dataclasses.fields(Project):
        if f.name in _NON_CSV_FIELDS:
            continue
        column = _find_column(columns, f.name)
        if column is not None:
            field_columns[f.name] = column
        elif f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING:
            missing.append(f.name)
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    category_columns = [c for c in columns if c == CATEGORIES_COLUMN or c.startswith(CATEGORY_PREFIX)]

    projects: List[Project] = []
    errors: List[str] = []
    for row_no, (_, row) in enumerate(frame.iterrows(), start=2):
        try:
            project = _row_to_project(row, field_columns, category_columns)
        except ValueError as exc:
            errors.append(f"row {row_no}: {exc}")
            continue
        if project is not None:
            projects.append(project)

    if errors:
        raise ValueError("CSV import failed: " + "; ".join(errors))
    return projects


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Compute the key metrics that are extracted for each imported store."""
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    return {
        "predicted_daily_orders": results["predicted_daily_orders"],
        "avg_item_price": results["avg_item_price"],
        "gross_profit_margin": results["gross_profit_margin"],
        "net_profit": results["net_profit"],
        "payback_period_months": results["payback_period_months"],
    }
