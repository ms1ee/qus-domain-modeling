"""Bulk import of projects from CSV using src/data/template.csv as the template."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .project_models import Project, parse_categories

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

ALIASES: Dict[str, List[str]] = {
    "name": ["name", "project_name", "store_name", "store"],
    "city": ["city"],
    "area": ["area", "region"],
    "business_circle_type": [
        "business_circle_type", "business_district_type", "business_circle",
        "district_type", "circle_type",
    ],
    "longitude": ["longitude", "lon", "lng"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "avg_price", "unit_price"],
    "daily_customers": ["daily_customers", "daily_exposure", "exposure"],
    "conversion_rate": ["conversion_rate", "in_store_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "marketing"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment"],
}

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

NUMERIC_DEFAULTS: Dict[str, float] = {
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

REQUIRED_FIELDS = ("avg_item_price", "daily_customers", "conversion_rate")

TEXT_DEFAULTS: Dict[str, str] = {
    "city": "",
    "area": "",
    "business_circle_type": "other",
}


def _normalize_column(column: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(column).strip().lower()).strip("_")


def _is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return str(value).strip().lower() in ("", "nan", "none")


def _to_float(value: Any, field: str, row_no: int) -> Optional[float]:
    if _is_empty(value):
        return None
    text = str(value).strip().replace(",", "")
    is_percent = text.endswith("%")
    text = text.rstrip("%").strip()
    try:
        number = float(text)
    except ValueError as exc:
        raise ValueError(f"Row {row_no}: field '{field}' is not numeric: {value!r}") from exc
    if is_percent:
        number /= 100.0
    if field in RATIO_FIELDS and number > 1.0:
        number /= 100.0  # values such as 30 are interpreted as 30%
    return number


def _parse_categories(row: Dict[str, Any], category_columns: Dict[str, str], row_no: int) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    if "categories" in row and not _is_empty(row["categories"]):
        try:
            categories = parse_categories(str(row["categories"]))
        except ValueError as exc:
            raise ValueError(f"Row {row_no}: {exc}") from exc
    for key, column in category_columns.items():
        value = _to_float(row.get(column), key, row_no)
        if value is not None and value > 0:
            categories[key] = categories.get(key, 0.0) + value
    if not categories:
        return {"general": 1.0}
    total = sum(categories.values())
    if total > 1.5:  # percentages such as 50, 30, 20
        categories = {k: v / 100.0 for k, v in categories.items()}
        total = sum(categories.values())
    if total > 0 and abs(total - 1.0) > 0.01:
        categories = {k: v / total for k, v in categories.items()}
    return categories


def import_projects_from_csv(path: Any = TEMPLATE_PATH) -> List[Project]:
    """Import projects from a CSV file. Key metrics are extracted automatically."""
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    frame.columns = [_normalize_column(c) for c in frame.columns]
    columns = set(frame.columns)

    column_map: Dict[str, str] = {}
    for field, aliases in ALIASES.items():
        for alias in aliases:
            if alias in columns:
                column_map[field] = alias
                break

    category_columns: Dict[str, str] = {}
    for column in frame.columns:
        for prefix in ("category_", "cat_"):
            if column.startswith(prefix) and len(column) > len(prefix):
                category_columns[column[len(prefix):]] = column
                break

    projects: List[Project] = []
    for index, record in enumerate(frame.to_dict(orient="records")):
        row_no = index + 2  # header is line 1
        if all(_is_empty(v) for v in record.values()):
            continue

        def raw(field: str) -> Any:
            column = column_map.get(field)
            return record.get(column) if column else None

        values: Dict[str, Any] = {}
        for field, default in NUMERIC_DEFAULTS.items():
            number = _to_float(raw(field), field, row_no)
            if number is None:
                if field in REQUIRED_FIELDS:
                    raise ValueError(f"Row {row_no}: required field '{field}' is missing")
                number = default
            values[field] = number

        for field in REQUIRED_FIELDS:
            if _is_empty(raw(field)):
                raise ValueError(f"Row {row_no}: required field '{field}' is missing")

        for field, default in TEXT_DEFAULTS.items():
            text = raw(field)
            values[field] = default if _is_empty(text) else str(text).strip()

        name = raw("name")
        values["name"] = f"store_{row_no - 1}" if _is_empty(name) else str(name).strip()

        categories = _parse_categories(record, category_columns, row_no)

        projects.append(
            Project(
                name=values["name"],
                city=values["city"],
                area=values["area"],
                business_circle_type=values["business_circle_type"],
                longitude=values["longitude"],
                latitude=values["latitude"],
                categories=categories,
                avg_item_price=values["avg_item_price"],
                daily_customers=values["daily_customers"],
                conversion_rate=values["conversion_rate"],
                ingredient_cost_ratio=values["ingredient_cost_ratio"],
                packaging_cost_ratio=values["packaging_cost_ratio"],
                monthly_rent=values["monthly_rent"],
                monthly_labor_cost=values["monthly_labor_cost"],
                monthly_marketing_cost=values["monthly_marketing_cost"],
                commission_rate=values["commission_rate"],
                platform_fee_rate=values["platform_fee_rate"],
                initial_investment=values["initial_investment"],
            )
        )
    return projects


def summarize_key_metrics(project: Project) -> Dict[str, Any]:
    """Return the key metrics extracted from a project."""
    return {
        "name": project.name,
        "city": project.city,
        "area": project.area,
        "business_circle_type": project.business_circle_type,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "initial_investment": project.initial_investment,
    }
