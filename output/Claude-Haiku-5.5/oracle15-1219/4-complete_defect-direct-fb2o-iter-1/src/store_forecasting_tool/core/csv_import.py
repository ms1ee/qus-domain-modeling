"""Bulk import of store projects from CSV files based on the template."""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import (
    NUMERIC_FIELDS,
    RATIO_FIELDS,
    STRING_FIELDS,
    Project,
    normalize_key,
)
from .validators import validate_project

logger = logging.getLogger(__name__)

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

REQUIRED_FIELDS = (
    "name",
    "city",
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
)

# Accepted header aliases (normalized) for every project field.
FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("project_name", "store_name", "store", "门店名称", "项目名称"),
    "city": ("城市",),
    "area": ("region", "district", "区域"),
    "business_circle_type": ("business_district_type", "circle_type", "business_circle", "商圈类型"),
    "longitude": ("lng", "lon", "经度"),
    "latitude": ("lat", "纬度"),
    "avg_item_price": ("average_item_price", "unit_price", "avg_price", "客单价"),
    "daily_customers": ("daily_traffic", "daily_customer", "日客流"),
    "conversion_rate": ("order_conversion_rate", "转化率"),
    "ingredient_cost_ratio": ("ingredient_ratio", "食材成本率"),
    "packaging_cost_ratio": ("packaging_ratio", "packaging_cost", "包装成本率"),
    "monthly_rent": ("rent", "月租金"),
    "monthly_labor_cost": ("labor_cost", "monthly_labor", "labor", "月人工成本"),
    "monthly_marketing_cost": ("marketing_cost", "marketing", "月营销费用"),
    "commission_rate": ("commission", "佣金率"),
    "platform_fee_rate": ("platform_fee", "平台服务费率"),
    "initial_investment": ("investment", "初始投资"),
}

CATEGORY_PREFIXES = ("category_", "cat_")


def _read_csv(path: Path) -> pd.DataFrame:
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding, keep_default_na=False)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"Cannot decode CSV file {path}: {last_error}")


def _build_column_map(columns: list[str]) -> dict[str, str]:
    normalized = {normalize_key(col): col for col in columns}
    mapping: dict[str, str] = {}
    for field_name in (*STRING_FIELDS, *NUMERIC_FIELDS):
        for alias in (field_name, *FIELD_ALIASES.get(field_name, ())):
            key = normalize_key(alias)
            if key in normalized:
                mapping[field_name] = normalized[key]
                break
    return mapping


def _to_number(value: Any) -> float | None:
    text = str(value).strip().replace(",", "")
    if text == "":
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if math.isnan(number):
        return None
    return number


def _as_ratio(value: float) -> float:
    """Accept ratios given either as fractions (0.3) or percentages (30)."""
    return value / 100.0 if value > 1.0 else value


def import_projects_from_csv(path: str | Path | None = None) -> list[Project]:
    """Import projects from a CSV file (defaults to the bundled template).

    Columns are matched by normalized header names. Category proportions are
    read from columns named ``category_<name>``. Rows with missing required
    values or validation errors are skipped and logged.
    """
    csv_path = Path(path) if path is not None else TEMPLATE_PATH
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = _read_csv(csv_path)
    mapping = _build_column_map(list(frame.columns))

    missing = [f for f in REQUIRED_FIELDS if f not in mapping]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    category_columns: dict[str, str] = {}
    for column in frame.columns:
        key = normalize_key(column)
        for prefix in CATEGORY_PREFIXES:
            if key.startswith(prefix) and len(key) > len(prefix):
                category_columns[key[len(prefix):]] = column
                break

    projects: list[Project] = []
    for row_index, row in frame.iterrows():
        values: dict[str, Any] = {}
        for field_name in STRING_FIELDS:
            column = mapping.get(field_name)
            values[field_name] = str(row[column]).strip() if column else ""

        skip_reason = None
        for field_name in NUMERIC_FIELDS:
            column = mapping.get(field_name)
            number = _to_number(row[column]) if column else None
            if number is None:
                if field_name in REQUIRED_FIELDS:
                    skip_reason = f"missing value for '{field_name}'"
                number = 0.0
            if field_name in RATIO_FIELDS:
                number = _as_ratio(number)
            values[field_name] = number
        if skip_reason:
            logger.warning("CSV row %s skipped: %s", row_index + 2, skip_reason)
            continue

        categories: dict[str, float] = {}
        for cat_name, column in category_columns.items():
            number = _to_number(row[column])
            if number is not None and number > 0:
                categories[cat_name] = _as_ratio(number)
        values["categories"] = categories

        project = Project(**values)
        errors, warnings = validate_project(project)
        for message in warnings:
            logger.warning("Project '%s': %s", project.name, message)
        if errors:
            logger.warning("CSV row %s skipped: %s", row_index + 2, "; ".join(errors))
            continue
        projects.append(project)

    return projects


def extract_key_metrics(project: Project) -> dict[str, float | str | int]:
    """Summarize the key metrics extracted for one imported project."""
    monthly_fixed = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    return {
        "name": project.name,
        "city": project.city,
        "business_circle_type": project.business_circle_type,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "monthly_fixed_cost_estimate": round(monthly_fixed, 2),
        "initial_investment": project.initial_investment,
        "category_count": len(project.categories),
    }
