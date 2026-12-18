"""Bulk CSV import of store records. ``src/data/template.csv`` is the import template."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .project_models import DATA_DIR, Project

TEMPLATE_PATH = DATA_DIR / "template.csv"

RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}

FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "store_name", "project_name", "store"],
    "city": ["city"],
    "area": ["area", "region"],
    "business_circle_type": ["business_circle_type", "business_district_type", "district_type", "circle_type"],
    "longitude": ["longitude", "lng", "lon"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_price", "avg_price", "price"],
    "daily_customers": ["daily_customers", "daily_passenger_flow", "passenger_flow", "exposure"],
    "conversion_rate": ["conversion_rate", "in_store_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "ingredient_cost"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio", "packaging_cost"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "marketing"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment"],
}


@dataclass
class CSVImportRecord:
    """Metadata of one CSV import operation."""

    file_path: str
    imported_at: datetime
    record_count: int


def _normalise_key(key: Any) -> str:
    return str(key).strip().lower().replace(" ", "_").replace("-", "_")


def _to_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    if value is None:
        return default
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        number = float(value)
        return default if math.isnan(number) else number
    text = str(value).strip().replace(",", "")
    if not text:
        return default
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    try:
        number = float(text)
    except ValueError:
        return default
    return number / 100.0 if is_percent else number


def _pick(row: Dict[str, Any], field_name: str, default: Any) -> Any:
    for alias in FIELD_ALIASES.get(field_name, [field_name]):
        value = row.get(alias)
        if value is not None and str(value).strip() != "":
            return value
    return default


def _parse_categories(row: Dict[str, Any]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    raw = row.get("categories")
    if raw is not None and str(raw).strip():
        try:
            parsed = json.loads(str(raw))
            if isinstance(parsed, dict):
                for key, value in parsed.items():
                    number = _to_float(value, 0.0)
                    if number and number > 0:
                        categories[str(key)] = number
        except json.JSONDecodeError:
            categories = {}
    if not categories:
        for key, value in row.items():
            if key.startswith("category_"):
                number = _to_float(value, 0.0)
                if number and number > 0:
                    label = key[len("category_"):].replace("_", " ").strip() or "Other"
                    categories[label] = number
    total = sum(categories.values())
    if total <= 0:
        return {"Other": 1.0}
    return {name: value / total for name, value in categories.items()}


def _row_to_project(row: Dict[str, Any], index: int) -> Project:
    def number(field_name: str, default: float = 0.0) -> float:
        value = _to_float(_pick(row, field_name, None), default)
        if value is None:
            value = default
        if field_name in RATIO_FIELDS and value > 1.0:
            value = value / 100.0
        return value

    name = str(_pick(row, "name", f"Store_{index}")).strip() or f"Store_{index}"
    return Project(
        name=name,
        city=str(_pick(row, "city", "")).strip(),
        area=str(_pick(row, "area", "")).strip(),
        business_circle_type=str(_pick(row, "business_circle_type", "mixed")).strip().lower() or "mixed",
        longitude=number("longitude"),
        latitude=number("latitude"),
        categories=_parse_categories(row),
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


def import_csv(file_path: Optional[str] = None) -> Tuple[List[Project], CSVImportRecord]:
    """Import projects from a CSV file (defaults to ``src/data/template.csv``).

    Column headers are matched case-insensitively against the Project fields
    (several aliases are accepted). Category proportions are read either from a
    JSON ``categories`` column or from columns prefixed with ``category_``.
    Returns ``(projects, record)``.
    """
    path = Path(file_path) if file_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    rows = [
        {_normalise_key(column): value for column, value in record.items()}
        for record in frame.to_dict(orient="records")
    ]

    projects: List[Project] = []
    for row in rows:
        if not any(str(value).strip() for value in row.values()):
            continue
        projects.append(_row_to_project(row, len(projects) + 1))

    record = CSVImportRecord(
        file_path=str(path),
        imported_at=datetime.now(),
        record_count=len(projects),
    )
    return projects, record
