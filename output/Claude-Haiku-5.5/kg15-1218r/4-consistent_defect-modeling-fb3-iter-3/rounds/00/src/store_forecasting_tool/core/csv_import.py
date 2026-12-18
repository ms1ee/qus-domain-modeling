"""Bulk import of key metrics from CSV files based on the template."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from ..config import TEMPLATE_CSV_PATH
from .project_models import (
    DEFAULT_CATEGORIES,
    DEFAULT_PROJECT_VALUES,
    NUMERIC_FIELDS,
    Project,
    parse_category_text,
)

COLUMN_ALIASES: Dict[str, str] = {
    "name": "name",
    "store_name": "name",
    "project_name": "name",
    "city": "city",
    "region": "area",
    "area": "area",
    "business_district_type": "business_circle_type",
    "business_circle_type": "business_circle_type",
    "district_type": "business_circle_type",
    "longitude": "longitude",
    "lng": "longitude",
    "lon": "longitude",
    "latitude": "latitude",
    "lat": "latitude",
    "avg_item_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "daily_customers": "daily_customers",
    "daily_traffic": "daily_customers",
    "conversion_rate": "conversion_rate",
    "ingredient_cost_ratio": "ingredient_cost_ratio",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_cost_ratio": "packaging_cost_ratio",
    "monthly_rent": "monthly_rent",
    "rent": "monthly_rent",
    "monthly_labor_cost": "monthly_labor_cost",
    "labor_cost": "monthly_labor_cost",
    "monthly_marketing_cost": "monthly_marketing_cost",
    "marketing_cost": "monthly_marketing_cost",
    "commission_rate": "commission_rate",
    "platform_fee_rate": "platform_fee_rate",
    "initial_investment": "initial_investment",
    "subsidy_rate": "subsidy_rate",
    "price_elasticity": "price_elasticity",
    "category_influence_factor": "category_influence_factor",
}


@dataclass
class CsvImportResult:
    file_path: str
    imported_at: datetime
    metrics: Dict[str, Any]
    extracted_metric_count: int
    warnings: List[str] = field(default_factory=list)


def _normalize_header(header: Any) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _parse_number(text: str) -> float:
    cleaned = text.strip()
    if cleaned.endswith("%"):
        return float(cleaned[:-1]) / 100.0
    return float(cleaned)


def import_csv(csv_path: Optional[Union[str, Path]] = None) -> CsvImportResult:
    """Read the first data row of a CSV file and extract key metrics."""
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [_normalize_header(c) for c in df.columns]
    if df.empty:
        raise ValueError("CSV file contains no data rows")

    row = df.iloc[0]
    metrics: Dict[str, Any] = {}
    warnings: List[str] = []
    category_values: Dict[str, float] = {}
    categories_text: Optional[str] = None

    for column, raw in row.items():
        text = str(raw).strip()
        if column == "categories":
            categories_text = text or None
            continue
        if column.startswith("category_"):
            if text:
                try:
                    category_values[column[len("category_"):]] = _parse_number(text)
                except ValueError:
                    warnings.append(f"ignored non-numeric category column '{column}'")
            continue
        canonical = COLUMN_ALIASES.get(column)
        if canonical is None:
            continue
        if text == "":
            continue
        if canonical in NUMERIC_FIELDS:
            try:
                metrics[canonical] = _parse_number(text)
            except ValueError:
                warnings.append(f"ignored non-numeric value for '{column}': {text}")
        else:
            metrics[canonical] = text

    categories: Dict[str, float] = {}
    if categories_text:
        categories.update(parse_category_text(categories_text))
    categories.update(category_values)
    if categories:
        metrics["categories"] = categories

    extracted = len(metrics)
    return CsvImportResult(
        file_path=str(path),
        imported_at=datetime.now(),
        metrics=metrics,
        extracted_metric_count=extracted,
        warnings=warnings,
    )


def build_project_from_import(result: CsvImportResult, name: Optional[str] = None) -> Project:
    """Create a Project from extracted metrics, filling gaps with defaults."""
    allowed = set(DEFAULT_PROJECT_VALUES) | {"name"}
    values: Dict[str, Any] = dict(DEFAULT_PROJECT_VALUES)
    values.update({k: v for k, v in result.metrics.items() if k in allowed})
    values["name"] = name or result.metrics.get("name") or "imported_store"
    categories = result.metrics.get("categories") or DEFAULT_CATEGORIES
    return Project(categories=dict(categories), **values)
