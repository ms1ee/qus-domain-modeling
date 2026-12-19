"""CSV bulk import of store projects using src/data/template.csv as the template."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from .project_models import DEFAULT_OPTIONAL_VALUES, FIELD_RANGES, Project

# <task root>/src/data/template.csv
TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type", "business_district_type", "business_circle", "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_customers", "daily_traffic", "exposure"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity_coefficient": ("price_elasticity_coefficient", "price_elasticity"),
    "category_influence_factor": ("category_influence_factor",),
}

STRING_FIELDS = ("name", "city", "area", "business_circle_type")


def _normalize(column: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(column).strip().lower()).strip("_")


def _find_column(column_map: Dict[str, str], aliases: tuple) -> Optional[str]:
    for alias in aliases:
        if alias in column_map:
            return column_map[alias]
    return None


def _parse_number(text: str) -> float:
    cleaned = str(text).strip().replace(",", "")
    is_percent = cleaned.endswith("%")
    cleaned = cleaned.rstrip("%").strip()
    value = float(cleaned)
    return value / 100.0 if is_percent else value


def _parse_categories(row: pd.Series, column_map: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for norm, original in column_map.items():
        if norm == "categories":
            raw = str(row[original]).strip()
            if raw:
                for part in re.split(r"[;|]", raw):
                    if ":" in part:
                        cat_name, ratio = part.split(":", 1)
                        if cat_name.strip():
                            categories[cat_name.strip()] = _parse_number(ratio)
        elif norm.startswith("category") and norm != "category_influence_factor":
            raw = str(row[original]).strip()
            if not raw:
                continue
            cat_name = re.sub(r"^category[\s_\-:]*", "", str(original).strip(), flags=re.IGNORECASE)
            cat_name = cat_name.strip() or str(original).strip()
            categories[cat_name] = _parse_number(raw)
    if not categories:
        categories = {"General": 1.0}
    return categories


def import_projects_from_csv(csv_path: Optional[object] = None) -> List[Project]:
    """Import one Project per data row of a CSV file.

    Key metrics are extracted by normalized column names (see FIELD_ALIASES).
    Columns named 'category_<name>' or a 'categories' column ('A:0.6;B:0.4')
    define the category composition.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    column_map = {_normalize(col): col for col in df.columns}

    projects: List[Project] = []
    for idx, row in df.iterrows():
        line_no = idx + 2  # header is line 1
        values: Dict[str, object] = {}

        for field_name, aliases in FIELD_ALIASES.items():
            column = _find_column(column_map, aliases)
            raw = str(row[column]).strip() if column is not None else ""

            if field_name in STRING_FIELDS:
                if field_name == "name" and not raw:
                    raw = f"store_{idx + 1}"
                values[field_name] = raw
                continue

            if raw == "":
                if field_name in DEFAULT_OPTIONAL_VALUES:
                    values[field_name] = float(DEFAULT_OPTIONAL_VALUES[field_name])
                    continue
                raise ValueError(f"Line {line_no}: missing required value for '{field_name}'.")
            try:
                values[field_name] = _parse_number(raw)
            except ValueError as exc:
                raise ValueError(
                    f"Line {line_no}: '{field_name}' value {raw!r} is not a number."
                ) from exc

        categories = _parse_categories(row, column_map)
        projects.append(
            Project(
                name=str(values["name"]),
                city=str(values["city"]),
                area=str(values["area"]),
                business_circle_type=str(values["business_circle_type"]),
                longitude=float(values["longitude"]),
                latitude=float(values["latitude"]),
                categories=categories,
                avg_item_price=float(values["avg_item_price"]),
                daily_customers=float(values["daily_customers"]),
                conversion_rate=float(values["conversion_rate"]),
                ingredient_cost_ratio=float(values["ingredient_cost_ratio"]),
                packaging_cost_ratio=float(values["packaging_cost_ratio"]),
                monthly_rent=float(values["monthly_rent"]),
                monthly_labor_cost=float(values["monthly_labor_cost"]),
                monthly_marketing_cost=float(values["monthly_marketing_cost"]),
                commission_rate=float(values["commission_rate"]),
                platform_fee_rate=float(values["platform_fee_rate"]),
                initial_investment=float(values["initial_investment"]),
                platform_subsidy_rate=float(values["platform_subsidy_rate"]),
                price_elasticity_coefficient=float(values["price_elasticity_coefficient"]),
                category_influence_factor=float(values["category_influence_factor"]),
            )
        )
    return projects
