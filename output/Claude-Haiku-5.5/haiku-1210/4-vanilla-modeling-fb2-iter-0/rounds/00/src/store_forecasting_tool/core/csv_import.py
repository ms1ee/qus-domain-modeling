"""Bulk import of store projects from CSV files using src/data/template.csv as the reference template."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Union

import pandas as pd

from .project_models import Project, parse_categories, parse_number

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "store_name", "project_name", "project", "store", "shop_name"),
    "city": ("city",),
    "area": ("area", "region", "district", "area_region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "circle_type",
        "district_type",
    ),
    "longitude": ("longitude", "lon", "lng"),
    "latitude": ("latitude", "lat"),
    "categories": ("categories", "category_composition"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "avg_price", "item_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "passenger_flow", "daily_traffic", "daily_customer"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "ingredient_cost_rate"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio", "packaging_cost_rate"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labour_cost", "monthly_labour_cost", "salary_cost"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost", "promotional_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment", "capex"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity_coefficient": ("price_elasticity_coefficient", "price_elasticity"),
    "category_influence_factor": ("category_influence_factor", "influence_factor"),
}

REQUIRED_NUMERIC = (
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

OPTIONAL_NUMERIC_DEFAULTS = {
    "longitude": 0.0,
    "latitude": 0.0,
    "platform_subsidy_rate": 0.05,
    "price_elasticity_coefficient": 1.5,
    "category_influence_factor": 1.0,
}

UNIT_SUFFIXES = ("_cny", "_rmb", "_yuan", "_pct", "_percent")


def _normalize_header(header: Any) -> str:
    text = re.sub(r"[^\w]+", "_", str(header).strip().lower())
    return text.strip("_")


def _read_csv(path: Path) -> pd.DataFrame:
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="gbk")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _build_header_map(columns: List[str]) -> Dict[str, str]:
    header_map: Dict[str, str] = {}
    for col in columns:
        norm = _normalize_header(col)
        header_map.setdefault(norm, col)
        for suffix in UNIT_SUFFIXES:
            if norm.endswith(suffix):
                header_map.setdefault(norm[: -len(suffix)], col)
    return header_map


def _resolve_field_columns(header_map: Mapping[str, str]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in header_map:
                mapping[field] = header_map[alias]
                break
    return mapping


def _row_to_project(row: Mapping[str, Any], index: int, mapping: Mapping[str, str],
                    category_columns: List[str]) -> Project:
    def cell(field: str) -> Optional[str]:
        column = mapping.get(field)
        if column is None:
            return None
        text = str(row.get(column, "")).strip()
        return text if text != "" else None

    def number(field: str) -> float:
        raw = cell(field)
        if raw is None:
            if field in REQUIRED_NUMERIC:
                raise ValueError(f"'{field}' is empty")
            return OPTIONAL_NUMERIC_DEFAULTS[field]
        return parse_number(raw, field)

    def text(field: str, default: str) -> str:
        raw = cell(field)
        return raw if raw is not None else default

    if "categories" in mapping and cell("categories") is not None:
        categories = parse_categories(cell("categories"))
    else:
        categories = {}
        for column in category_columns:
            raw = str(row.get(column, "")).strip()
            if raw == "":
                continue
            ratio = parse_number(raw, column)
            if ratio <= 0:
                continue
            name = re.sub(r"^(category|cat)[\s_\-:]*", "", column.strip(), flags=re.IGNORECASE).strip()
            categories[name or column] = ratio
        if not categories:
            categories = {"General": 1.0}

    project = Project(
        name=text("name", f"store_{index}"),
        city=text("city", ""),
        area=text("area", ""),
        business_circle_type=text("business_circle_type", "Other"),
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
    project.platform_subsidy_rate = number("platform_subsidy_rate")
    project.price_elasticity_coefficient = number("price_elasticity_coefficient")
    project.category_influence_factor = number("category_influence_factor")
    return project


def import_projects_from_csv(source_path: Union[str, Path],
                             template_path: Union[str, Path] = TEMPLATE_PATH) -> List[Project]:
    """Import one project per data row of a CSV file.

    Columns are matched to project fields by normalised header names (see FIELD_ALIASES).
    Category composition can be given as a 'categories' column (e.g. 'Main:0.6;Drink:0.4')
    or as one column per category named 'category_<name>' holding the proportion.
    ``template_path`` is referenced in error messages to guide users to the expected layout.
    """
    source = Path(source_path)
    if not source.exists():
        raise FileNotFoundError(f"CSV file not found: {source}")

    df = _read_csv(source)
    header_map = _build_header_map(list(df.columns))
    mapping = _resolve_field_columns(header_map)

    missing = [field for field in REQUIRED_NUMERIC if field not in mapping]
    if missing:
        raise ValueError(
            "CSV is missing required columns: " + ", ".join(missing)
            + f". Use the template at {template_path} as reference."
        )

    category_columns = [
        col for col in df.columns
        if re.match(r"^(category|cat)_.+", _normalize_header(col))
    ]

    projects: List[Project] = []
    for index, row in enumerate(df.to_dict("records"), start=2):
        if all(str(value).strip() == "" for value in row.values()):
            continue
        try:
            projects.append(_row_to_project(row, index, mapping, category_columns))
        except ValueError as exc:
            raise ValueError(f"CSV row {index}: {exc}") from exc

    if not projects:
        raise ValueError(f"No data rows found in {source}")
    return projects


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Run the forecast and cost analysis for a project and return its key metrics."""
    from ..analysis.prediction_engine import predict_daily_orders
    from ..analysis.cost_analyzer import analyze_costs_and_profits

    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    return {
        "average_daily_orders": float(results["predicted_daily_orders"]),
        "customer_unit_price": float(results["avg_item_price"]),
        "gross_profit_margin": float(results["gross_profit_margin"]),
        "net_profit": float(results["net_profit"]),
        "payback_period_months": float(results["payback_period_months"]),
    }
