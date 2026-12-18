"""Bulk import of projects from CSV, using src/data/template.csv as the template.

Each CSV row describes one store. Column names are matched case-insensitively
after normalisation (spaces and punctuation become underscores), and common
aliases are accepted. Categories can be given either as ``category_<name>``
columns or as a single ``categories`` column such as ``Rice:0.5;Noodle:0.5``.
Percent values (e.g. ``35%``) and values above 1 for ratio fields are converted
to ratios automatically.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from ..analysis.cost_analyzer import analyze_costs_and_profits
from ..analysis.prediction_engine import predict_daily_orders
from .project_models import NUMERIC_FIELDS, RATIO_FIELDS, TEXT_FIELDS, Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

CATEGORY_PREFIXES = ("category_", "cat_")

COLUMN_ALIASES: Dict[str, str] = {
    "store_name": "name",
    "store": "name",
    "store_id": "name",
    "project_name": "name",
    "region": "area",
    "district": "area",
    "district_type": "business_circle_type",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "long": "longitude",
    "lat": "latitude",
    "price": "avg_item_price",
    "avg_price": "avg_item_price",
    "average_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_exposure": "daily_customers",
    "in_store_conversion": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "ingredient_cost": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "packaging_cost": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "monthly_labor": "monthly_labor_cost",
    "labour_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "promotion_cost": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
    "capex": "initial_investment",
    "subsidy": "subsidy_rate",
    "elasticity": "price_elasticity",
    "price_elasticity_coefficient": "price_elasticity",
    "category_influence": "category_influence_factor",
}

REQUIRED_IMPORT_FIELDS = (
    "city",
    "area",
    "business_circle_type",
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

ALL_IMPORT_FIELDS = set(NUMERIC_FIELDS) | set(TEXT_FIELDS)


def _canonical_column(name: Any) -> str:
    text = str(name).strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return COLUMN_ALIASES.get(text, text)


def _parse_ratio(text: str) -> float:
    cleaned = text.strip().replace(",", "").replace(" ", "")
    if cleaned.endswith("%"):
        return float(cleaned[:-1]) / 100.0
    value = float(cleaned)
    return value / 100.0 if value > 1.0 else value


def _parse_plain(text: str) -> float:
    return float(text.strip().replace(",", ""))


def _parse_category_list(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", text):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, value = part.split(":", 1)
        elif "=" in part:
            name, value = part.split("=", 1)
        else:
            raise ValueError(f"Cannot parse category entry '{part}'")
        result[name.strip()] = _parse_ratio(value)
    return result


def import_projects_from_csv(csv_path: Optional[Any] = None) -> List[Project]:
    """Import projects from a CSV file (defaults to src/data/template.csv)."""
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_canonical_column(col) for col in frame.columns]

    projects: List[Project] = []
    for index, row in frame.iterrows():
        row_number = index + 2  # header is line 1
        data: Dict[str, Any] = {}
        categories: Dict[str, float] = {}
        has_content = False

        for column, raw in row.items():
            text = str(raw).strip()
            if not text:
                continue
            has_content = True
            try:
                prefix = next((p for p in CATEGORY_PREFIXES if column.startswith(p)), None)
                if prefix is not None:
                    category_name = column[len(prefix):]
                    if category_name:
                        categories[category_name] = _parse_ratio(text)
                    continue
                if column == "categories":
                    categories.update(_parse_category_list(text))
                    continue
                if column not in ALL_IMPORT_FIELDS:
                    continue
                if column in TEXT_FIELDS:
                    data[column] = text
                elif column in RATIO_FIELDS:
                    data[column] = _parse_ratio(text)
                else:
                    data[column] = _parse_plain(text)
            except ValueError as exc:
                raise ValueError(f"Row {row_number}, column '{column}': {exc}") from exc

        if not has_content:
            continue

        missing = [f for f in REQUIRED_IMPORT_FIELDS if f not in data]
        if missing:
            raise ValueError(f"Row {row_number}: missing required fields {missing}")

        data.setdefault("name", f"store_{index + 1}")
        data["categories"] = categories or {"default": 1.0}
        projects.append(Project(**data))

    return projects


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Extract the key metrics (orders, price, margin, profit, payback) for a project."""
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    return {
        "predicted_daily_orders": analysis["predicted_daily_orders"],
        "avg_item_price": analysis["avg_item_price"],
        "gross_profit_margin": analysis["gross_profit_margin"],
        "net_profit": analysis["net_profit"],
        "payback_period_months": analysis["payback_period_months"],
    }
