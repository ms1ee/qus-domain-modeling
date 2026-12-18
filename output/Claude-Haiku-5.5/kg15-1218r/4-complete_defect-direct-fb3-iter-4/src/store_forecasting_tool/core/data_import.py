"""CSV bulk import of store projects using src/data/template.csv as the reference template."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from .paths import TEMPLATE_PATH
from .project_models import Project

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
NUMERIC_FIELDS = (
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
)
RATIO_FIELDS = (
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate",
)

DEFAULTS = {
    "name": "",
    "city": "",
    "area": "",
    "business_circle_type": "community",
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 30.0,
    "daily_customers": 200.0,
    "conversion_rate": 0.30,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 40000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.06,
    "platform_fee_rate": 0.03,
    "initial_investment": 300000.0,
}

# Common header spellings mapped onto Project field names
ALIASES = {
    "store_name": "name",
    "store": "name",
    "project_name": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "business_circle": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "lat": "latitude",
    "price": "avg_item_price",
    "avg_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_customer_flow": "daily_customers",
    "passenger_flow": "daily_customers",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "monthly_labor": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
}


def _normalize_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _parse_number(raw, row_no: int, column: str) -> Optional[float]:
    if raw is None or pd.isna(raw):
        return None
    text = str(raw).strip()
    if text == "":
        return None
    is_percent = text.endswith("%")
    text = text.rstrip("%").replace(",", "").strip()
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"Row {row_no}, column '{column}': '{raw}' is not a number.") from exc
    if is_percent:
        value /= 100.0
    return value


def _normalize_categories(categories: Dict[str, float]) -> Dict[str, float]:
    if not categories:
        return {"general": 1.0}
    if max(categories.values()) > 1.0:
        categories = {k: v / 100.0 for k, v in categories.items()}
    total = sum(categories.values())
    if total <= 0:
        return {"general": 1.0}
    return {k: v / total for k, v in categories.items()}


def import_projects_from_csv(path: Optional[Path] = None) -> List[Project]:
    """Import projects from a CSV file.

    Columns are matched to Project fields by (normalized) header name, using common aliases.
    Columns named category_<name> become category ratios (percentages are accepted).
    Missing values fall back to DEFAULTS.
    """
    csv_path = Path(path) if path is not None else TEMPLATE_PATH
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_header(c) for c in frame.columns]

    projects: List[Project] = []
    for position, (_, row) in enumerate(frame.iterrows()):
        row_no = position + 2  # header occupies line 1
        text_values: Dict[str, str] = {}
        numeric_values: Dict[str, float] = {}
        categories: Dict[str, float] = {}

        for column in frame.columns:
            raw = row[column]
            if column.startswith("category_"):
                ratio = _parse_number(raw, row_no, column)
                if ratio is not None:
                    categories[column[len("category_"):]] = ratio
                continue
            target = ALIASES.get(column, column)
            if target in TEXT_FIELDS:
                text = "" if pd.isna(raw) else str(raw).strip()
                if text:
                    text_values[target] = text
            elif target in NUMERIC_FIELDS:
                number = _parse_number(raw, row_no, column)
                if number is not None:
                    numeric_values[target] = number

        name = text_values.get("name") or f"store_{position + 1}"
        kwargs = {}
        for key in TEXT_FIELDS:
            kwargs[key] = text_values.get(key, DEFAULTS[key]) if key != "name" else name
        for key in NUMERIC_FIELDS:
            value = numeric_values.get(key, float(DEFAULTS[key]))
            if key in RATIO_FIELDS and value > 1.0:
                value /= 100.0
            kwargs[key] = float(value)
        kwargs["categories"] = _normalize_categories(categories)
        projects.append(Project(**kwargs))

    return projects
