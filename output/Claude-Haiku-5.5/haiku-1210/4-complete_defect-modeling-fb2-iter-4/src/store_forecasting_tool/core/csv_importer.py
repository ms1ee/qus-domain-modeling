"""Bulk import of store data from CSV files (template: src/data/template.csv)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .project_models import Project

# <task root>/src/store_forecasting_tool/core/csv_importer.py -> src/data/template.csv
TEMPLATE_PATH: Path = Path(__file__).resolve().parents[2] / "data" / "template.csv"

# alternative column names -> canonical project field names
ALIASES: Dict[str, str] = {
    "store_name": "name",
    "store": "name",
    "shop_name": "name",
    "shop": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "district_type": "business_circle_type",
    "lng": "longitude",
    "lon": "longitude",
    "long": "longitude",
    "lat": "latitude",
    "avg_price": "avg_item_price",
    "average_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "daily_passengers": "daily_customers",
    "daily_traffic": "daily_customers",
    "traffic": "daily_customers",
    "order_conversion_rate": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "ingredient_cost": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "packaging_cost": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labour_cost": "monthly_labor_cost",
    "monthly_labour_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "monthly_promotion_cost": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
    "initial_capital": "initial_investment",
}

NUMERIC_IMPORT_FIELDS = (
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


def _canonical_header(header: str) -> str:
    """Normalize a CSV header into a snake_case key and resolve aliases."""
    key = re.sub(r"[^a-z0-9_]+", "_", str(header).strip().lower()).strip("_")
    return ALIASES.get(key, key)


def _parse_number(text: str, default: float, warnings: List[str], label: str) -> float:
    """Parse a numeric cell. Supports thousand separators and percentage signs."""
    if text is None or str(text).strip() == "":
        return default
    cleaned = str(text).replace(",", "").strip()
    is_percent = cleaned.endswith("%")
    cleaned = cleaned.rstrip("%").strip()
    try:
        value = float(cleaned)
    except ValueError:
        warnings.append(f"{label}: cannot parse '{text}', using {default}.")
        return default
    return value / 100.0 if is_percent else value


def _parse_categories(raw: Dict[str, str], warnings: List[str], label: str) -> Dict[str, float]:
    """Collect category proportions from ``category_<name>`` columns or a ``categories`` column."""
    categories: Dict[str, float] = {}
    for key, value in raw.items():
        if key.startswith("category_") and key != "category_" and str(value).strip():
            cat_name = key[len("category_"):]
            categories[cat_name] = _parse_number(value, 0.0, warnings, f"{label} {key}")

    cell = raw.get("categories", "")
    if cell:
        for part in re.split(r"[;|]", cell):
            if not part.strip():
                continue
            sep = ":" if ":" in part else "="
            cat_name, _, cat_value = part.partition(sep)
            if cat_name.strip():
                categories[cat_name.strip()] = _parse_number(
                    cat_value, 0.0, warnings, f"{label} categories"
                )

    categories = {k: max(0.0, v) for k, v in categories.items()}
    total = sum(categories.values())
    if total > 1.5:  # proportions given as percentages
        categories = {k: v / 100.0 for k, v in categories.items()}
        total = sum(categories.values())
    if total > 0:
        categories = {k: v / total for k, v in categories.items()}
    return categories


def import_projects_from_csv(
    csv_path: Optional[Path] = None,
    warnings: Optional[List[str]] = None,
) -> List[Project]:
    """Import projects from a CSV file and extract the key metrics.

    Each non-empty row becomes one :class:`Project`. Unknown columns are ignored;
    missing numeric values default to 0 and are reported in ``warnings``.
    """
    path = Path(csv_path) if csv_path is not None else TEMPLATE_PATH
    collected: List[str] = warnings if warnings is not None else []

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    columns = [_canonical_header(c) for c in frame.columns]

    projects: List[Project] = []
    for position, row in enumerate(frame.itertuples(index=False, name=None), start=1):
        raw: Dict[str, str] = {}
        for column, value in zip(columns, row):
            text = str(value).strip()
            if text and not raw.get(column):
                raw[column] = text
        if not raw:
            continue

        label = f"Row {position}"
        numbers: Dict[str, float] = {}
        for field in NUMERIC_IMPORT_FIELDS:
            numbers[field] = _parse_number(raw.get(field, ""), 0.0, collected, f"{label} {field}")

        projects.append(
            Project(
                name=raw.get("name") or f"store_{position}",
                city=raw.get("city", ""),
                area=raw.get("area", ""),
                business_circle_type=raw.get("business_circle_type", ""),
                longitude=numbers["longitude"],
                latitude=numbers["latitude"],
                categories=_parse_categories(raw, collected, label),
                avg_item_price=numbers["avg_item_price"],
                daily_customers=numbers["daily_customers"],
                conversion_rate=numbers["conversion_rate"],
                ingredient_cost_ratio=numbers["ingredient_cost_ratio"],
                packaging_cost_ratio=numbers["packaging_cost_ratio"],
                monthly_rent=numbers["monthly_rent"],
                monthly_labor_cost=numbers["monthly_labor_cost"],
                monthly_marketing_cost=numbers["monthly_marketing_cost"],
                commission_rate=numbers["commission_rate"],
                platform_fee_rate=numbers["platform_fee_rate"],
                initial_investment=numbers["initial_investment"],
            )
        )
    return projects
