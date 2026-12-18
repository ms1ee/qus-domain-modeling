"""Bulk import of store projects from CSV files (template: src/data/template.csv)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from .project_models import (
    FLOAT_FIELDS,
    RATIO_FIELDS,
    TEXT_FIELDS,
    Project,
    default_categories,
    parse_category_text,
    parse_ratio,
)

FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "store_name", "store", "project_name", "shop_name"],
    "city": ["city"],
    "area": ["area", "region", "district", "county"],
    "business_circle_type": [
        "business_circle_type",
        "business_circle",
        "business_district_type",
        "business_district",
        "circle_type",
        "district_type",
    ],
    "longitude": ["longitude", "lng", "lon", "long"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "avg_price", "average_price", "unit_price", "item_price"],
    "daily_customers": ["daily_customers", "daily_customer_count", "daily_traffic", "customers_per_day"],
    "conversion_rate": ["conversion_rate", "order_conversion_rate", "order_conversion"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "ingredient_cost_pct", "food_cost_ratio"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio", "packaging_cost_pct"],
    "monthly_rent": ["monthly_rent", "rent", "rent_monthly"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "labour_cost", "monthly_labor", "salary_cost"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "promotion_cost", "promotional_cost"],
    "commission_rate": ["commission_rate", "commission", "commission_pct"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee", "delivery_platform_fee"],
    "initial_investment": ["initial_investment", "investment", "capex", "startup_cost"],
}

CATEGORIES_COLUMNS = ("categories", "category_mix", "category_composition")
CATEGORY_PREFIXES = ("category_", "cat_")
SUMMARY_FIELDS = (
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


def normalize_header(header) -> str:
    """Normalise a CSV header, e.g. ``"Avg Item Price (CNY)"`` -> ``"avg_item_price"``."""
    text = str(header).strip().lower()
    text = re.sub(r"[\(（\[].*?[\)）\]]", "", text)
    text = re.sub(r"[^0-9a-z_]+", "_", text)
    return text.strip("_")


def _alias_lookup() -> Dict[str, str]:
    lookup: Dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        lookup[field_name] = field_name
        for alias in aliases:
            lookup[alias] = field_name
    return lookup


def _parse_number(raw: str, field_name: str) -> float:
    if field_name in RATIO_FIELDS:
        value = parse_ratio(raw)
        # Ratios written as whole numbers (e.g. 32 for 32%) are converted.
        if value > 1.0:
            value /= 100.0
        return value
    return float(raw.replace(",", ""))


def import_projects_from_csv(path: Union[str, Path]) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns ``(projects, messages)``. Column headers are matched against the
    Project field names and common aliases; ``category_<name>`` columns (or a
    ``categories`` column such as ``main_meal:0.5|beverage:0.3``) define the
    category mix. Rows that cannot be parsed are skipped and reported in messages.
    """
    csv_path = Path(path)
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    lookup = _alias_lookup()

    field_columns: Dict[str, str] = {}
    category_columns: Dict[str, str] = {}
    categories_column: Optional[str] = None
    ignored: List[str] = []
    messages: List[str] = []

    used_fields = set()
    for column in frame.columns:
        key = normalize_header(column)
        if key in lookup:
            field_name = lookup[key]
            if field_name in used_fields:
                ignored.append(str(column))
            else:
                used_fields.add(field_name)
                field_columns[column] = field_name
        elif key in CATEGORIES_COLUMNS:
            categories_column = column
        elif key.startswith(CATEGORY_PREFIXES):
            category_name = key
            for prefix in CATEGORY_PREFIXES:
                if category_name.startswith(prefix):
                    category_name = category_name[len(prefix):]
                    break
            category_name = re.sub(r"_(ratio|share|pct|percent)$", "", category_name)
            if category_name:
                category_columns[column] = category_name
            else:
                ignored.append(str(column))
        else:
            ignored.append(str(column))

    if ignored:
        messages.append("Ignored columns: " + ", ".join(ignored))

    projects: List[Project] = []
    for position, (_, row) in enumerate(frame.iterrows()):
        line_number = position + 2  # header occupies line 1
        values = {column: str(row[column]).strip() for column in frame.columns}
        if not any(values.values()):
            continue

        data: Dict[str, object] = {}
        errors: List[str] = []
        for column, field_name in field_columns.items():
            raw = values[column]
            if raw == "":
                continue
            if field_name in TEXT_FIELDS:
                data[field_name] = raw
            else:
                try:
                    data[field_name] = _parse_number(raw, field_name)
                except ValueError:
                    errors.append(f"{field_name}='{raw}' is not numeric")

        categories: Dict[str, float] = {}
        for column, category_name in category_columns.items():
            raw = values[column]
            if raw == "":
                continue
            try:
                categories[category_name] = parse_ratio(raw)
            except ValueError:
                errors.append(f"category '{category_name}'='{raw}' is not numeric")
        if categories_column is not None and values[categories_column]:
            try:
                categories.update(parse_category_text(values[categories_column]))
            except ValueError as exc:
                errors.append(str(exc))

        if errors:
            messages.append(f"Row {line_number} skipped: " + "; ".join(errors))
            continue

        if categories:
            total = sum(categories.values())
            if total > 0:
                categories = {k: v / total for k, v in categories.items()}
            data["categories"] = categories
        else:
            data["categories"] = default_categories()

        data.setdefault("name", f"imported_store_{line_number}")
        projects.append(Project.from_dict(data))

    messages.insert(0, f"Imported {len(projects)} store(s) from {csv_path.name}")
    return projects, messages


def summarize_projects(projects: List[Project]) -> Dict[str, float]:
    """Extract key averaged metrics from imported projects."""
    summary: Dict[str, float] = {"store_count": float(len(projects))}
    if not projects:
        return summary
    for field_name in SUMMARY_FIELDS:
        values = [float(getattr(project, field_name)) for project in projects]
        summary[f"avg_{field_name}"] = sum(values) / len(values)
    return summary
