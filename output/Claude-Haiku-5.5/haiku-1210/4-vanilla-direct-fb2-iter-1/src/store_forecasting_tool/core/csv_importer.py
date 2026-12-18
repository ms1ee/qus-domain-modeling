"""Bulk CSV import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

import json
import re
from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd

from .project_models import TEMPLATE_CSV, TEXT_FIELDS, Project

PROJECT_FIELDS = tuple(f.name for f in fields(Project))
NUMERIC_FIELDS = tuple(
    n for n in PROJECT_FIELDS if n not in TEXT_FIELDS and n != "categories"
)
OPTIONAL_DEFAULTS = {
    "packaging_cost_ratio": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "monthly_marketing_cost": 0.0,
    "initial_investment": 0.0,
}

ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("store_name", "project_name", "store", "shop_name", "门店名称", "项目名称"),
    "city": ("city_name", "城市"),
    "area": ("region", "district", "area_name", "区域"),
    "business_circle_type": ("business_district_type", "circle_type", "business_type", "商圈类型"),
    "longitude": ("lng", "lon", "long", "经度"),
    "latitude": ("lat", "纬度"),
    "avg_item_price": ("average_price", "avg_price", "unit_price", "price", "客单价"),
    "daily_customers": ("daily_passenger_flow", "passenger_flow", "daily_traffic", "日客流量"),
    "conversion_rate": ("in_store_conversion_rate", "conversion", "转化率"),
    "ingredient_cost_ratio": ("ingredient_ratio", "food_cost_ratio", "食材成本占比"),
    "packaging_cost_ratio": ("packaging_ratio", "包材成本占比"),
    "monthly_rent": ("rent", "月租金"),
    "monthly_labor_cost": ("labor_cost", "labor", "月人力成本"),
    "monthly_marketing_cost": ("marketing_cost", "marketing", "月营销费用"),
    "commission_rate": ("commission", "佣金比例"),
    "platform_fee_rate": ("platform_fee", "delivery_platform_fee", "平台服务费率"),
    "initial_investment": ("investment", "capex", "初始投资"),
    "categories": ("category_mix", "品类占比"),
}


def _normalize_header(header: Any) -> str:
    text = str(header).strip().lower()
    return re.sub(r"[\s\-]+", "_", text)


def _canonical_map(columns) -> Dict[str, str]:
    alias_lookup: Dict[str, str] = {}
    for field_name, aliases in ALIASES.items():
        for alias in aliases:
            alias_lookup[alias.lower()] = field_name
    mapping: Dict[str, str] = {}
    for column in columns:
        normalized = _normalize_header(column)
        if normalized in PROJECT_FIELDS:
            mapping[column] = normalized
        elif normalized in alias_lookup:
            mapping[column] = alias_lookup[normalized]
        elif normalized in ("categories", "category_mix"):
            mapping[column] = "categories"
        elif re.match(r"^(category|cat)_.+", normalized):
            mapping[column] = "category:" + re.sub(r"^(category|cat)_", "", normalized)
    return mapping


def _to_number(text: Any, label: str) -> float:
    raw = str(text).strip().replace(",", "")
    is_percent = raw.endswith("%")
    if is_percent:
        raw = raw[:-1].strip()
    try:
        number = float(raw)
    except ValueError as exc:
        raise ValueError(f"{label} value '{text}' is not a number") from exc
    return number / 100.0 if is_percent else number


def _parse_category_text(text: Any) -> Dict[str, float]:
    raw = str(text).strip()
    if not raw:
        return {}
    if raw.startswith("{"):
        data = json.loads(raw)
        return {str(k): _to_number(v, "category") for k, v in data.items()}
    result: Dict[str, float] = {}
    for part in re.split(r"[;|,]", raw):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2:
            raise ValueError(f"invalid category entry '{part}' (expected name:ratio)")
        result[pieces[0].strip()] = _to_number(pieces[1], "category")
    return result


def import_projects_from_csv(
    csv_path: Optional[Union[str, Path]] = None,
) -> Tuple[List[Project], List[str]]:
    """Import projects from CSV. Returns (projects, row_error_messages)."""
    path = Path(csv_path) if csv_path else TEMPLATE_CSV
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    mapping = _canonical_map(frame.columns)

    projects: List[Project] = []
    errors: List[str] = []
    for index, row in frame.iterrows():
        line_no = index + 2
        values: Dict[str, str] = {}
        category_values: Dict[str, float] = {}
        category_map: Dict[str, float] = {}
        try:
            for column, field_name in mapping.items():
                raw = str(row[column]).strip()
                if field_name.startswith("category:"):
                    if raw:
                        category_values[field_name[len("category:"):]] = _to_number(raw, "category")
                elif field_name == "categories":
                    category_map.update(_parse_category_text(raw))
                else:
                    values[field_name] = raw

            if not any(values.values()) and not category_values and not category_map:
                continue

            kwargs: Dict[str, Any] = {}
            for field_name in TEXT_FIELDS:
                kwargs[field_name] = values.get(field_name, "")
            if not kwargs["name"]:
                raise ValueError("store name is empty")

            for field_name in NUMERIC_FIELDS:
                raw = values.get(field_name, "")
                if raw == "":
                    if field_name in OPTIONAL_DEFAULTS:
                        kwargs[field_name] = OPTIONAL_DEFAULTS[field_name]
                        continue
                    raise ValueError(f"missing value for '{field_name}'")
                kwargs[field_name] = _to_number(raw, field_name)

            categories = dict(category_map)
            categories.update(category_values)
            if not categories:
                categories = {"main": 1.0}
            kwargs["categories"] = categories
            projects.append(Project(**kwargs))
        except (ValueError, json.JSONDecodeError) as exc:
            errors.append(f"line {line_no}: {exc}")
    return projects, errors


def extract_key_metrics(project: Project) -> Dict[str, float]:
    """Extract the key metrics of an imported project for quick review."""
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    return {
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "variable_cost_ratio": variable_ratio,
        "monthly_fixed_costs_excl_depreciation": (
            project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
        ),
        "initial_investment": project.initial_investment,
    }
