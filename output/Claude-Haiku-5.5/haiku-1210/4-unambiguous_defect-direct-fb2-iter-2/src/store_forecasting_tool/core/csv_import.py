"""Bulk import of projects from CSV files using src/data/template.csv as the template."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import NUMERIC_FIELDS, Project, normalize_key

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

# normalized header -> Project field name
FIELD_ALIASES = {
    "name": "name",
    "project_name": "name",
    "store_name": "name",
    "store": "name",
    "门店名称": "name",
    "项目名称": "name",
    "city": "city",
    "城市": "city",
    "area": "area",
    "region": "area",
    "district": "area",
    "region_district": "area",
    "区域": "area",
    "行政区": "area",
    "business_circle_type": "business_circle_type",
    "business_type": "business_circle_type",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "商圈类型": "business_circle_type",
    "longitude": "longitude",
    "lng": "longitude",
    "lon": "longitude",
    "经度": "longitude",
    "latitude": "latitude",
    "lat": "latitude",
    "纬度": "latitude",
    "avg_item_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "average_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "customer_unit_price": "avg_item_price",
    "客单价": "avg_item_price",
    "daily_customers": "daily_customers",
    "daily_exposure": "daily_customers",
    "daily_traffic": "daily_customers",
    "daily_customer_flow": "daily_customers",
    "日均客流": "daily_customers",
    "conversion_rate": "conversion_rate",
    "in_store_conversion_rate": "conversion_rate",
    "in_store_conversion": "conversion_rate",
    "转化率": "conversion_rate",
    "ingredient_cost_ratio": "ingredient_cost_ratio",
    "ingredient_ratio": "ingredient_cost_ratio",
    "food_cost_ratio": "ingredient_cost_ratio",
    "食材成本率": "ingredient_cost_ratio",
    "packaging_cost_ratio": "packaging_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "包材成本率": "packaging_cost_ratio",
    "monthly_rent": "monthly_rent",
    "rent": "monthly_rent",
    "月租金": "monthly_rent",
    "monthly_labor_cost": "monthly_labor_cost",
    "labor_cost": "monthly_labor_cost",
    "monthly_labor": "monthly_labor_cost",
    "人力成本": "monthly_labor_cost",
    "monthly_marketing_cost": "monthly_marketing_cost",
    "marketing_cost": "monthly_marketing_cost",
    "monthly_marketing": "monthly_marketing_cost",
    "营销费用": "monthly_marketing_cost",
    "commission_rate": "commission_rate",
    "commission": "commission_rate",
    "佣金率": "commission_rate",
    "platform_fee_rate": "platform_fee_rate",
    "platform_fee": "platform_fee_rate",
    "service_fee_rate": "platform_fee_rate",
    "平台服务费率": "platform_fee_rate",
    "initial_investment": "initial_investment",
    "investment": "initial_investment",
    "初始投资": "initial_investment",
    "subsidy_rate": "subsidy_rate",
    "platform_subsidy_rate": "subsidy_rate",
    "price_elasticity": "price_elasticity",
    "elasticity": "price_elasticity",
    "category_influence_factor": "category_influence_factor",
    "categories": "categories",
    "category_ratios": "categories",
    "品类占比": "categories",
}

CATEGORY_PREFIXES = ("category_", "category:", "cat_")


def _parse_number(raw: str, column: str) -> float:
    text = str(raw).strip().replace(",", "")
    try:
        if text.endswith("%"):
            return float(text[:-1]) / 100.0
        return float(text)
    except ValueError as exc:
        raise ValueError(f"column '{column}' has a non-numeric value '{raw}'") from exc


def _parse_category_text(text: str) -> dict[str, float]:
    result: dict[str, float] = {}
    for part in re.split(r"[;|]", text.replace("：", ":")):
        if not part.strip():
            continue
        separator = ":" if ":" in part else "="
        if separator not in part:
            raise ValueError(f"invalid category entry '{part}' (expected name:ratio)")
        name, value = part.split(separator, 1)
        result[name.strip()] = _parse_number(value, name.strip())
    return result


def _map_headers(headers: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    field_map: dict[str, str] = {}
    category_cols: dict[str, str] = {}
    for column in headers:
        key = normalize_key(column)
        if key in FIELD_ALIASES:
            field_map[column] = FIELD_ALIASES[key]
            continue
        for prefix in CATEGORY_PREFIXES:
            if key.startswith(prefix) and len(key) > len(prefix):
                category_cols[column] = key[len(prefix):]
                break
    return field_map, category_cols


def _read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    df = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
    if df is None:
        raise ValueError(f"Unable to decode CSV file: {path}")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _row_to_project(
    row: dict[str, Any],
    field_map: dict[str, str],
    category_cols: dict[str, str],
    line_no: int,
) -> Project:
    values: dict[str, Any] = {}
    categories: dict[str, float] = {}
    for column, field_name in field_map.items():
        raw = str(row.get(column, "")).strip()
        if raw == "":
            continue
        if field_name == "categories":
            categories.update(_parse_category_text(raw))
        elif field_name in NUMERIC_FIELDS:
            values[field_name] = _parse_number(raw, column)
        else:
            values[field_name] = raw
    for column, category in category_cols.items():
        raw = str(row.get(column, "")).strip()
        if raw == "":
            continue
        categories[category] = _parse_number(raw, column)
    if not categories:
        raise ValueError("no category composition found in this row")
    values["categories"] = categories
    values.setdefault("name", f"store_row_{line_no}")
    return Project.from_dict(values)


def import_projects_from_csv(path: str | Path | None = None) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Args:
        path: CSV file path; defaults to src/data/template.csv.

    Returns:
        (projects, errors) where errors lists row-level problems.
    """
    csv_path = Path(path) if path is not None else TEMPLATE_PATH
    df = _read_csv(csv_path)
    field_map, category_cols = _map_headers(list(df.columns))
    projects: list[Project] = []
    errors: list[str] = []
    for line_no, row in enumerate(df.to_dict(orient="records"), start=2):
        if all(str(value).strip() == "" for value in row.values()):
            continue
        try:
            projects.append(_row_to_project(row, field_map, category_cols, line_no))
        except (ValueError, TypeError) as exc:
            errors.append(f"line {line_no}: {exc}")
    return projects, errors


def extract_key_metrics(project: Project) -> dict[str, Any]:
    """Extract the key metrics shown after an import."""
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    dominant = ""
    if project.categories:
        dominant = max(project.categories.items(), key=lambda item: item[1])[0]
    return {
        "name": project.name,
        "city": project.city,
        "area": project.area,
        "business_circle_type": project.business_circle_type,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "variable_cost_ratio": round(variable_ratio, 4),
        "monthly_fixed_cost": project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
        "category_count": len(project.categories),
        "dominant_category": dominant,
    }
