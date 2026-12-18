"""Bulk import of store projects from CSV (template: src/data/template.csv)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Union

import pandas as pd

from .project_models import (
    NUMERIC_FIELDS,
    RATIO_FIELDS,
    Project,
    parse_category_text,
    scale_percentages,
)

COLUMN_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "store_name", "store", "project_name", "project"],
    "city": ["city"],
    "area": ["area", "region", "district"],
    "business_circle_type": [
        "business_circle_type",
        "business_circle",
        "business_district_type",
        "business_type",
        "circle_type",
    ],
    "longitude": ["longitude", "lng", "lon"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "avg_price", "unit_price"],
    "daily_customers": ["daily_customers", "daily_customer_flow", "daily_traffic", "traffic"],
    "conversion_rate": ["conversion_rate", "in_store_conversion_rate", "conversion"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "monthly_labor", "labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "promotion_cost"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment"],
}

CATEGORY_PREFIXES = ("category_", "cat_")


def _normalize_header(header: str) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _to_number(text: str, field: str) -> float:
    cleaned = str(text).replace(",", "").replace("%", "").replace("\u00a5", "").strip()
    if cleaned == "":
        return 0.0
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"Cannot parse value '{text}' for field '{field}'") from exc
    if field in RATIO_FIELDS and ("%" in str(text) or value > 1.0):
        value = value / 100.0
    return value


def _extract_categories(record: Dict[str, str]) -> Dict[str, float]:
    raw: Dict[str, float] = {}
    for key, value in record.items():
        for prefix in CATEGORY_PREFIXES:
            if key.startswith(prefix) and len(key) > len(prefix) and value != "":
                try:
                    raw[key[len(prefix):]] = float(str(value).replace("%", "").strip())
                except ValueError as exc:
                    raise ValueError(f"Cannot parse category value '{value}' for '{key}'") from exc
                break
    if raw:
        return scale_percentages(raw)
    if record.get("categories", ""):
        return parse_category_text(record["categories"])
    return {"main": 1.0}


def _record_to_project(record: Dict[str, str], position: int) -> Project:
    def pick(field: str) -> str:
        for alias in COLUMN_ALIASES[field]:
            value = record.get(alias, "")
            if value not in ("", None):
                return str(value).strip()
        return ""

    kwargs: dict = {
        "name": pick("name") or f"store_{position}",
        "city": pick("city"),
        "area": pick("area"),
        "business_circle_type": pick("business_circle_type"),
    }
    for field in NUMERIC_FIELDS:
        kwargs[field] = _to_number(pick(field), field)
    kwargs["categories"] = _extract_categories(record)
    return Project(**kwargs)


def import_projects_from_csv(path: Union[str, Path]) -> List[Project]:
    """Read a CSV file and return one Project per non-empty row."""
    csv_path = Path(path)
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_header(c) for c in frame.columns]
    projects: List[Project] = []
    for position, (_, row) in enumerate(frame.iterrows(), start=1):
        record = {str(k): ("" if v is None else str(v).strip()) for k, v in row.items()}
        if not any(record.values()):
            continue
        try:
            projects.append(_record_to_project(record, position))
        except ValueError as exc:
            raise ValueError(f"Row {position}: {exc}") from exc
    return projects


def extract_key_metrics(project: Project) -> dict:
    """Extract the key metrics shown after an import."""
    return {
        "name": project.name,
        "city": project.city,
        "area": project.area,
        "business_circle_type": project.business_circle_type,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
    }
