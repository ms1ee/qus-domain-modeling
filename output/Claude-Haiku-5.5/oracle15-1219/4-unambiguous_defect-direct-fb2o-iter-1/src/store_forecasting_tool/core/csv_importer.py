"""Bulk import of projects from CSV using src/data/template.csv as the template.

Column headers are matched case-insensitively against known aliases. Category
columns may be named "category_<name>" / "cat_<name>" (values are ratios or
percentages), or supplied as a single "categories" column such as
"Dine-in:0.5;Takeaway:0.3;Snacks:0.2". Missing fields fall back to defaults.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Set

import pandas as pd

from .paths import TEMPLATE_CSV
from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    Project,
)

FIELD_ALIASES = {
    "name": ["name", "project_name", "store_name", "store", "门店名称", "项目名称"],
    "city": ["city", "城市"],
    "area": ["area", "region", "district", "区域"],
    "business_circle_type": [
        "business_circle_type", "business_district_type", "circle_type",
        "business_district", "商圈类型",
    ],
    "longitude": ["longitude", "lng", "lon", "long", "经度"],
    "latitude": ["latitude", "lat", "纬度"],
    "avg_item_price": ["avg_item_price", "average_item_price", "unit_price", "avg_price", "客单价"],
    "daily_customers": ["daily_customers", "daily_traffic", "daily_customer_flow", "daily_visitors", "日均客流"],
    "conversion_rate": ["conversion_rate", "order_conversion_rate", "转化率"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio", "食材成本占比"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio", "包装成本占比"],
    "monthly_rent": ["monthly_rent", "rent", "月租金"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "monthly_labor", "人工成本"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "promotion_cost", "营销费用"],
    "commission_rate": ["commission_rate", "commission", "佣金比例"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee", "平台服务费率"],
    "initial_investment": ["initial_investment", "investment", "初始投资"],
    "platform_subsidy_rate": ["platform_subsidy_rate", "subsidy_rate", "平台补贴率"],
    "price_elasticity": ["price_elasticity", "elasticity"],
    "category_influence_factor": ["category_influence_factor", "category_factor"],
}

DEFAULTS = {
    "city": "",
    "area": "",
    "business_circle_type": "default",
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 35.0,
    "daily_customers": 300.0,
    "conversion_rate": 0.30,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 20000.0,
    "monthly_labor_cost": 30000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.10,
    "platform_fee_rate": 0.06,
    "initial_investment": 300000.0,
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}

RATIO_FIELDS = {
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate", "platform_subsidy_rate",
}
TEXT_FIELDS = {"name", "city", "area", "business_circle_type"}


def _to_float(text, default: float) -> float:
    if text is None:
        return default
    raw = str(text).strip().replace(",", "")
    if raw == "" or raw.lower() in ("nan", "none", "null"):
        return default
    is_percent = raw.endswith("%")
    raw = raw.rstrip("%").strip()
    try:
        value = float(raw)
    except ValueError:
        return default
    return value / 100.0 if is_percent else value


def _read_csv(path: Path) -> pd.DataFrame:
    last_error: Optional[Exception] = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"Cannot decode CSV file {path}: {last_error}")


def _parse_categories_text(text: str) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for part in str(text).replace("|", ";").split(";"):
        if ":" not in part:
            continue
        key, value = part.split(":", 1)
        number = _to_float(value, 0.0)
        if key.strip() and number > 0:
            result[key.strip()] = number
    return result


def import_projects_from_csv(path: Optional[Path] = None) -> List[Project]:
    """Import projects from a CSV file and return them as Project objects."""
    csv_path = Path(path) if path is not None else TEMPLATE_CSV
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = _read_csv(csv_path)
    frame.columns = [str(c).strip().lower().replace(" ", "_") for c in frame.columns]
    headers = list(frame.columns)

    consumed: Set[str] = set()
    field_column: Dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in headers:
                field_column[field_name] = alias
                consumed.add(alias)
                break

    category_columns = {}
    categories_column = "categories" if "categories" in headers else None
    if categories_column:
        consumed.add(categories_column)
    for header in headers:
        if header in consumed:
            continue
        for prefix in ("category_", "cat_"):
            if header.startswith(prefix) and len(header) > len(prefix):
                category_columns[header[len(prefix):]] = header
                consumed.add(header)
                break

    projects: List[Project] = []
    for index, row in frame.iterrows():
        def cell(field_name: str) -> str:
            column = field_column.get(field_name)
            return "" if column is None else str(row[column])

        values = {}
        for field_name, default in DEFAULTS.items():
            if field_name in TEXT_FIELDS:
                continue
            number = _to_float(cell(field_name), float(default))
            if field_name in RATIO_FIELDS and number > 1.0:
                number = number / 100.0
            values[field_name] = number

        categories: Dict[str, float] = {}
        for cat_name, column in category_columns.items():
            number = _to_float(row[column], 0.0)
            if number > 1.0:
                number = number / 100.0
            if number > 0:
                categories[cat_name] = number
        if categories_column:
            categories.update(_parse_categories_text(str(row[categories_column])))

        name = cell("name").strip() or f"store_{index + 1}"
        projects.append(
            Project(
                name=name,
                city=cell("city").strip() or DEFAULTS["city"],
                area=cell("area").strip() or DEFAULTS["area"],
                business_circle_type=cell("business_circle_type").strip() or DEFAULTS["business_circle_type"],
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
                platform_subsidy_rate=values["platform_subsidy_rate"],
                price_elasticity=values["price_elasticity"],
                category_influence_factor=values["category_influence_factor"],
            )
        )
    return projects
