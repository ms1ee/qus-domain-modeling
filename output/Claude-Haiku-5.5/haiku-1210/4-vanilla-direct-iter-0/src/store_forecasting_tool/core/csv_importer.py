"""Bulk CSV import of projects using src/data/template.csv as the template."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd

from .project_io import TEMPLATE_PATH
from .project_models import Project

FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name", "store", "project"),
    "city": ("city",),
    "area": ("area", "region", "district", "area_region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "district_type",
        "circle_type",
        "business_type",
    ),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price", "item_price"),
    "daily_customers": ("daily_customers", "daily_passenger_flow", "daily_traffic", "exposure", "daily_exposure"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "instore_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor", "salary"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment", "capex"),
}

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

DEFAULT_VALUES: Dict[str, float] = {
    "longitude": 116.4,
    "latitude": 39.9,
    "avg_item_price": 35.0,
    "daily_customers": 800.0,
    "conversion_rate": 0.15,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 60000.0,
    "monthly_marketing_cost": 8000.0,
    "commission_rate": 0.18,
    "platform_fee_rate": 0.03,
    "initial_investment": 600000.0,
}

DEFAULT_TEXT: Dict[str, str] = {
    "city": "Unknown",
    "area": "Unknown",
    "business_circle_type": "mixed",
}

DEFAULT_CATEGORIES: Dict[str, float] = {"main_dish": 0.5, "side_dish": 0.2, "beverage": 0.3}


def _normalize_header(header: Any) -> str:
    text = str(header).strip().lower()
    return re.sub(r"[\s\-]+", "_", text)


def _is_empty(value: Any) -> bool:
    text = str(value).strip() if value is not None else ""
    return text == "" or text.lower() == "nan"


def _cell(row: Dict[str, Any], field_name: str) -> Optional[str]:
    for alias in FIELD_ALIASES[field_name]:
        if alias in row and not _is_empty(row[alias]):
            return str(row[alias]).strip()
    return None


def _parse_ratio(text: str) -> float:
    value = float(text.replace("%", "").strip())
    if value > 1.0:
        value /= 100.0
    return value


def _parse_categories(row: Dict[str, Any], warnings: List[str], label: str) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for key, value in row.items():
        for prefix in ("category_", "cat_"):
            if key.startswith(prefix) and len(key) > len(prefix):
                if not _is_empty(value):
                    try:
                        categories[key[len(prefix):]] = _parse_ratio(str(value))
                    except ValueError:
                        warnings.append(f"{label}: invalid ratio for {key}, ignored.")
                break

    if not categories and not _is_empty(row.get("categories")):
        text = str(row["categories"]).strip()
        try:
            parsed = json.loads(text)
            categories = {str(k): _parse_ratio(str(v)) for k, v in dict(parsed).items()}
        except (ValueError, TypeError, json.JSONDecodeError):
            try:
                categories = {}
                for part in text.split(";"):
                    if ":" in part:
                        cat_name, ratio_text = part.split(":", 1)
                        categories[cat_name.strip()] = _parse_ratio(ratio_text)
            except ValueError:
                warnings.append(f"{label}: could not parse categories, defaults used.")
                categories = {}

    if not categories:
        categories = dict(DEFAULT_CATEGORIES)

    total = sum(categories.values())
    if total > 0 and abs(total - 1.0) > 1e-6:
        categories = {k: v / total for k, v in categories.items()}
        warnings.append(f"{label}: category ratios normalized to sum to 1.0.")
    return categories


def _number(row: Dict[str, Any], field_name: str, label: str, warnings: List[str]) -> float:
    text = _cell(row, field_name)
    if text is None:
        warnings.append(f"{label}: '{field_name}' missing, default {DEFAULT_VALUES[field_name]} used.")
        return float(DEFAULT_VALUES[field_name])
    try:
        value = float(text.replace(",", ""))
    except ValueError:
        warnings.append(f"{label}: '{field_name}' value '{text}' invalid, default used.")
        return float(DEFAULT_VALUES[field_name])
    if field_name in RATIO_FIELDS and value > 1.0:
        value /= 100.0
    return value


def import_projects_with_warnings(path: Union[str, Path, None] = None) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file. Returns (projects, warnings)."""
    csv_path = Path(path) if path else TEMPLATE_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    frame.columns = [_normalize_header(col) for col in frame.columns]

    projects: List[Project] = []
    warnings: List[str] = []
    for position, row in enumerate(frame.to_dict(orient="records"), start=1):
        if all(_is_empty(value) for value in row.values()):
            continue
        name = _cell(row, "name") or f"store_{position}"
        label = f"Row {position} ({name})"

        texts = {}
        for field_name, default in DEFAULT_TEXT.items():
            value = _cell(row, field_name)
            if value is None:
                warnings.append(f"{label}: '{field_name}' missing, default '{default}' used.")
                value = default
            texts[field_name] = value

        numbers = {
            field_name: _number(row, field_name, label, warnings)
            for field_name in DEFAULT_VALUES
        }
        categories = _parse_categories(row, warnings, label)

        projects.append(
            Project(
                name=name,
                city=texts["city"],
                area=texts["area"],
                business_circle_type=texts["business_circle_type"],
                categories=categories,
                **numbers,
            )
        )
    return projects, warnings


def import_projects_from_csv(path: Union[str, Path, None] = None) -> List[Project]:
    """Import projects from a CSV file (default: src/data/template.csv)."""
    projects, _warnings = import_projects_with_warnings(path)
    return projects


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Extract headline metrics for an imported project (forecast and cost results)."""
    # Local imports keep the core package free of import-time dependencies on analysis.
    from ..analysis.cost_analyzer import analyze_costs_and_profits
    from ..analysis.prediction_engine import predict_daily_orders

    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    return {
        "estimated_daily_orders": float(analysis["predicted_daily_orders"]),
        "estimated_monthly_revenue": float(analysis["monthly_revenue"]),
        "monthly_fixed_costs": float(analysis["monthly_fixed_costs"]),
        "variable_cost_ratio": float(analysis["variable_cost_ratio"]),
        "contribution_per_order": float(analysis["contribution_per_order"]),
        "net_profit": float(analysis["net_profit"]),
    }
