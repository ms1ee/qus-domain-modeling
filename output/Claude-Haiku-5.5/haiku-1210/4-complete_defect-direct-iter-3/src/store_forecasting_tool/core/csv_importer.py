"""Bulk CSV import of store projects using src/data/template.csv as the template."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_models import Project, parse_categories_text, parse_number

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
NUMERIC_FIELDS = (
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
)
OPTIONAL_FIELDS = {
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence": 1.0,
}
ALIASES = {
    "store_name": "name",
    "store": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "lat": "latitude",
}


def _normalize_column(column: Any) -> str:
    text = str(column).strip().lower().replace(" ", "_").replace("-", "_")
    return ALIASES.get(text, text)


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return str(value).strip() == ""


def _categories_from_row(row: pd.Series, columns: List[str], row_no: int) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for col in columns:
        if col.startswith("category_") and not _is_blank(row[col]):
            cat_name = col[len("category_"):]
            try:
                categories[cat_name] = parse_number(row[col])
            except ValueError as exc:
                raise ValueError(f"Row {row_no}: invalid ratio for {col}: {exc}") from exc
    if not categories and "categories" in columns and not _is_blank(row["categories"]):
        try:
            categories = parse_categories_text(str(row["categories"]))
        except ValueError as exc:
            raise ValueError(f"Row {row_no}: invalid categories: {exc}") from exc
    total = sum(categories.values())
    if total > 1.5:  # ratios given as percentages, e.g. 50, 30, 20
        categories = {k: v / 100.0 for k, v in categories.items()}
    return categories


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import projects from a CSV file (default: src/data/template.csv).

    Column names are normalized (case-insensitive, spaces/hyphens -> underscores).
    Category ratios may be given as columns named ``category_<name>`` or as a single
    ``categories`` column (e.g. ``Rice:0.4;Noodles:0.6``). Key metrics are extracted
    into Project objects; validation is performed later by the validator.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df.columns = [_normalize_column(c) for c in df.columns]
    columns = list(df.columns)

    required = list(TEXT_FIELDS) + list(NUMERIC_FIELDS)
    missing = [c for c in required if c not in columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    projects: List[Project] = []
    for idx, row in df.iterrows():
        row_no = int(idx) + 2  # header is line 1
        if all(_is_blank(v) for v in row.values):
            continue
        values: Dict[str, Any] = {}
        for field in TEXT_FIELDS:
            values[field] = str(row[field]).strip()
        if not values["name"]:
            raise ValueError(f"Row {row_no}: store name is empty")
        for field in NUMERIC_FIELDS:
            if _is_blank(row[field]):
                raise ValueError(f"Row {row_no}: value for '{field}' is empty")
            try:
                values[field] = parse_number(row[field])
            except ValueError as exc:
                raise ValueError(f"Row {row_no}: invalid value for '{field}': {exc}") from exc
        for field, default in OPTIONAL_FIELDS.items():
            if field in columns and not _is_blank(row[field]):
                try:
                    values[field] = parse_number(row[field])
                except ValueError as exc:
                    raise ValueError(f"Row {row_no}: invalid value for '{field}': {exc}") from exc
            else:
                values[field] = default
        values["categories"] = _categories_from_row(row, columns, row_no)
        projects.append(Project(**values))
    return projects


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Key metrics automatically extracted for an imported project."""
    variable_ratio = (
        project.ingredient_cost_ratio + project.packaging_cost_ratio
        + project.commission_rate + project.platform_fee_rate
    )
    return {
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "variable_cost_ratio": round(variable_ratio, 4),
        "fixed_monthly_cost": project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
    }
