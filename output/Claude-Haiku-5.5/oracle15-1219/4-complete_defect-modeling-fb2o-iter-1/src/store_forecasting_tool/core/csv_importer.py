"""Bulk import of store projects from CSV using src/data/template.csv as the template."""

from __future__ import annotations

from pathlib import Path
from typing import List, Union

import pandas as pd

from .project_models import Project

# core/ -> store_forecasting_tool/ -> src/
TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

TEXT_FIELDS = {
    "name": "",
    "city": "",
    "area": "",
    "business_circle_type": "",
}

NUMERIC_FIELDS = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 0.0,
    "daily_customers": 0.0,
    "conversion_rate": 0.0,
    "ingredient_cost_ratio": 0.0,
    "packaging_cost_ratio": 0.0,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
}

COLUMN_ALIASES = {
    "store_name": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "lng": "longitude",
    "lon": "longitude",
    "lat": "latitude",
    "price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_customer_flow": "daily_customers",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
}

CATEGORY_PREFIX = "category_"


def _normalise_column(column: str) -> str:
    name = str(column).strip().lower().replace(" ", "_").replace("-", "_")
    return COLUMN_ALIASES.get(name, name)


def read_template_columns(template_path: Union[str, Path, None] = None) -> List[str]:
    """Return the column names defined in the import template."""
    path = Path(template_path) if template_path else TEMPLATE_PATH
    frame = pd.read_csv(path, nrows=0, encoding="utf-8-sig")
    return [str(c) for c in frame.columns]


def import_projects_from_csv(csv_path: Union[str, Path]) -> List[Project]:
    """Import projects from a CSV file. Key metrics are extracted automatically.

    Category columns are named ``category_<category name>`` and hold the ratio.
    """
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    frame.columns = [_normalise_column(c) for c in frame.columns]

    projects: List[Project] = []
    for index, row in frame.iterrows():
        values = [str(v).strip() for v in row.tolist()]
        if not any(values):
            continue
        line_no = index + 2  # header is line 1

        values_map = {}
        for key, default in TEXT_FIELDS.items():
            raw = str(row.get(key, "")).strip() if key in frame.columns else ""
            values_map[key] = raw or default
        if not values_map["name"]:
            raise ValueError(f"Row {line_no}: store name is missing.")

        for key, default in NUMERIC_FIELDS.items():
            raw = str(row.get(key, "")).strip() if key in frame.columns else ""
            if raw == "":
                values_map[key] = default
                continue
            try:
                values_map[key] = float(raw)
            except ValueError as exc:
                raise ValueError(f"Row {line_no}: invalid number for {key}: {raw!r}") from exc

        categories = {}
        for column in frame.columns:
            if column.startswith(CATEGORY_PREFIX):
                raw = str(row.get(column, "")).strip()
                if raw == "":
                    continue
                try:
                    categories[column[len(CATEGORY_PREFIX):]] = float(raw)
                except ValueError as exc:
                    raise ValueError(f"Row {line_no}: invalid ratio for {column}: {raw!r}") from exc

        projects.append(Project(categories=categories, **values_map))
    return projects
