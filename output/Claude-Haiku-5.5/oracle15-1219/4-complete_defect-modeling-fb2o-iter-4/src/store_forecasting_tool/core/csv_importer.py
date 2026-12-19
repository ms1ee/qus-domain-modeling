"""Bulk import of store projects from CSV files based on data/template.csv."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List

import pandas as pd

from .project_models import Project, parse_category_text

# <task root>/src/data/template.csv
TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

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
)
TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

COLUMN_ALIASES = {
    "store_name": "name",
    "store": "name",
    "project_name": "name",
    "region": "area",
    "business_district_type": "business_circle_type",
    "district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "lat": "latitude",
    "unit_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "customer_flow": "daily_customers",
    "daily_customer_flow": "daily_customers",
    "conversion": "conversion_rate",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "monthly_labor": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
    "initial_cost": "initial_investment",
}


def _canonical_column(name: str) -> str:
    normalised = re.sub(r"[\s\-]+", "_", str(name).strip().lower())
    return COLUMN_ALIASES.get(normalised, normalised)


def _to_float(raw, field_name: str, line: int) -> float:
    text = str(raw).strip()
    if text == "":
        raise ValueError(f"line {line}: '{field_name}' is empty")
    try:
        return float(text)
    except ValueError as exc:
        raise ValueError(f"line {line}: '{field_name}' value '{text}' is not a number") from exc


def import_projects_from_csv(csv_path) -> List[Project]:
    """Import projects from a CSV file.

    Column names are matched after normalisation (lower case, underscores).
    Category proportions come from either a ``categories`` column
    (``Rice:0.5;Noodles:0.3``) or ``category_<name>`` columns.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_canonical_column(column) for column in frame.columns]

    missing = [field_name for field_name in NUMERIC_FIELDS if field_name not in frame.columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    category_columns = [c for c in frame.columns if c.startswith("category_")]
    projects: List[Project] = []
    for index, row in frame.iterrows():
        line = int(index) + 2
        kwargs: Dict[str, object] = {}
        for field_name in NUMERIC_FIELDS:
            kwargs[field_name] = _to_float(row[field_name], field_name, line)
        for field_name in TEXT_FIELDS:
            kwargs[field_name] = str(row[field_name]).strip() if field_name in frame.columns else ""
        if not kwargs["name"]:
            kwargs["name"] = f"store_{line - 1}"

        if "categories" in frame.columns and str(row["categories"]).strip():
            categories = parse_category_text(str(row["categories"]))
        else:
            categories = {}
            for column in category_columns:
                if str(row[column]).strip():
                    categories[column[len("category_"):]] = _to_float(row[column], column, line)
        if not categories:
            raise ValueError(f"line {line}: no category proportions given")
        kwargs["categories"] = categories

        projects.append(Project(**kwargs))
    return projects


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Return the key metrics shown to the user after an import."""
    return {
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "initial_investment": project.initial_investment,
    }
