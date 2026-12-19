"""Bulk CSV import of projects using src/data/template.csv as the template."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Union

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    DEPRECIATION_MONTHS,
    NUMERIC_FIELDS,
    Project,
)

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
FIELD_DEFAULTS = {
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence": DEFAULT_CATEGORY_INFLUENCE,
}
CATEGORY_PREFIX = "category_"


def parse_number(raw, default: float = 0.0, field_name: str = "") -> float:
    """Parse a CSV cell into a float. Accepts percentages such as '35%'."""
    text = "" if raw is None else str(raw).strip()
    if text == "" or text.lower() in ("nan", "none", "null"):
        return float(default)
    is_percent = text.endswith("%")
    text = text.rstrip("%").replace(",", "").strip()
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"{field_name}: '{raw}' is not a number") from exc
    return value / 100.0 if is_percent else value


def _parse_categories(values: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    raw_json = values.get("categories", "")
    if raw_json:
        data = json.loads(raw_json)
        if not isinstance(data, dict):
            raise ValueError("categories must be a JSON object")
        for key, value in data.items():
            categories[str(key)] = parse_number(value, 0.0, "categories")
    for column, cell in values.items():
        if column.startswith(CATEGORY_PREFIX) and cell != "":
            categories[column[len(CATEGORY_PREFIX):]] = parse_number(cell, 0.0, column)
    if categories and max(categories.values()) > 1.0:
        categories = {k: v / 100.0 for k, v in categories.items()}
    return categories


def _row_to_project(values: Dict[str, str]) -> Project:
    kwargs: Dict[str, object] = {}
    for field_name in TEXT_FIELDS:
        kwargs[field_name] = values.get(field_name, "")
    if not kwargs["name"]:
        raise ValueError("'name' is required")
    for field_name in NUMERIC_FIELDS:
        kwargs[field_name] = parse_number(
            values.get(field_name, ""), FIELD_DEFAULTS.get(field_name, 0.0), field_name
        )
    kwargs["categories"] = _parse_categories(values)
    return Project(**kwargs)


def import_projects_from_csv(csv_path: Union[str, Path]) -> List[Project]:
    """Import projects from a CSV file. Column names follow the Project field names."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [str(c).strip() for c in frame.columns]

    projects: List[Project] = []
    for index, row in frame.iterrows():
        values = {str(k).strip(): ("" if v is None else str(v).strip()) for k, v in row.items()}
        if not any(values.values()):
            continue
        try:
            projects.append(_row_to_project(values))
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Row {index + 2}: {exc}") from exc
    return projects


def extract_key_metrics(project: Project) -> Dict[str, object]:
    """Extract the key metrics shown to the user right after import."""
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    monthly_fixed = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + project.initial_investment / DEPRECIATION_MONTHS
    )
    return {
        "name": project.name,
        "city": project.city,
        "area": project.area,
        "business_circle_type": project.business_circle_type,
        "daily_customers": project.daily_customers,
        "avg_item_price": project.avg_item_price,
        "conversion_rate": project.conversion_rate,
        "variable_cost_ratio": round(variable_ratio, 4),
        "monthly_fixed_cost": round(monthly_fixed, 2),
        "category_count": len(project.categories),
    }
