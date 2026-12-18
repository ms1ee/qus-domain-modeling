"""Bulk import of store projects from CSV using src/data/template.csv as the template."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from .project_models import NUMERIC_FIELDS, TEMPLATE_CSV_PATH, TEXT_FIELDS, Project

RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
REQUIRED_FIELDS = ("avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio")

# Normalised header aliases (lower case, underscores). English and Chinese names accepted.
FIELD_ALIASES = {
    "name": ["name", "store_name", "project_name", "store", "门店名称", "项目名称"],
    "city": ["city", "城市"],
    "area": ["area", "region", "district", "区域", "行政区"],
    "business_circle_type": [
        "business_circle_type", "business_district_type", "circle_type", "商圈类型",
    ],
    "longitude": ["longitude", "lon", "lng", "经度"],
    "latitude": ["latitude", "lat", "纬度"],
    "avg_item_price": ["avg_item_price", "average_price", "unit_price", "avg_price", "客单价"],
    "daily_customers": ["daily_customers", "daily_passengers", "daily_traffic", "日客流"],
    "conversion_rate": ["conversion_rate", "order_conversion_rate", "转化率"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "food_cost_ratio", "ingredient_ratio", "原料成本占比"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio", "包材成本占比"],
    "monthly_rent": ["monthly_rent", "rent", "月租金"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "labor", "人力成本"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "marketing", "营销费用"],
    "commission_rate": ["commission_rate", "commission", "佣金比例"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee", "平台服务费率"],
    "initial_investment": ["initial_investment", "investment", "初始投资"],
}

# Category columns: "category_<name>", "cat_<name>" or "品类_<name>" hold ratios.
CATEGORY_PREFIXES = ("category_", "cat_", "品类_")


def _normalize_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", header.strip().lower())


def _parse_number(text: Optional[str]) -> Optional[float]:
    if text is None:
        return None
    cleaned = re.sub(r"[¥$元,\s]", "", str(text))
    if not cleaned:
        return None
    is_percent = cleaned.endswith("%")
    if is_percent:
        cleaned = cleaned[:-1]
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"not a number: {text!r}") from exc
    return value / 100.0 if is_percent else value


def _resolve_columns(headers: List[str]) -> Tuple[Dict[str, str], Dict[str, str], Optional[str]]:
    field_map: Dict[str, str] = {}
    category_map: Dict[str, str] = {}
    json_column: Optional[str] = None
    for header in headers:
        if header is None:
            continue
        norm = _normalize_header(header)
        if norm == "categories":
            json_column = header
            continue
        matched_category = False
        for prefix in CATEGORY_PREFIXES:
            if norm.startswith(prefix) and len(norm) > len(prefix):
                category_map[header] = norm[len(prefix):]
                matched_category = True
                break
        if matched_category:
            continue
        for field, aliases in FIELD_ALIASES.items():
            if field not in field_map and norm in aliases:
                field_map[field] = header
                break
    return field_map, category_map, json_column


def _row_to_project(
    row: Dict[str, str],
    row_index: int,
    field_map: Dict[str, str],
    category_map: Dict[str, str],
    json_column: Optional[str],
) -> Project:
    data: Dict[str, object] = {}
    for field in TEXT_FIELDS:
        header = field_map.get(field)
        data[field] = (row.get(header) or "").strip() if header else ""
    if not data["name"]:
        data["name"] = f"store_{row_index}"

    for field in NUMERIC_FIELDS:
        header = field_map.get(field)
        value = _parse_number(row.get(header)) if header else None
        if value is None:
            if field in REQUIRED_FIELDS:
                raise ValueError(f"missing required value '{field}'")
            value = 0.0
        if field in RATE_FIELDS and value > 1.0:
            value /= 100.0
        data[field] = value

    categories: Dict[str, float] = {}
    for header, cname in category_map.items():
        value = _parse_number(row.get(header))
        if value is None:
            continue
        categories[cname] = value / 100.0 if value > 1.0 else value
    if json_column:
        raw = (row.get(json_column) or "").strip()
        if raw:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError("categories JSON must be an object")
            for key, value in parsed.items():
                categories[str(key)] = float(value)
    data["categories"] = categories
    return Project.from_dict(data)


def import_projects_from_csv(path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import projects from a CSV file (defaults to src/data/template.csv).

    Column names are matched against the project fields (English or Chinese aliases).
    Rates may be given as fractions, percentages ("35%") or plain percentage numbers (35).
    Category ratios are read from columns named category_<name>.
    """
    csv_path = Path(path) if path else TEMPLATE_CSV_PATH
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    with open(csv_path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        headers = list(reader.fieldnames or [])
        field_map, category_map, json_column = _resolve_columns(headers)
        missing = [f for f in REQUIRED_FIELDS if f not in field_map]
        if missing:
            raise ValueError("CSV is missing required columns: " + ", ".join(missing))

        projects: List[Project] = []
        for row_number, row in enumerate(reader, start=2):
            if not any((value or "").strip() for value in row.values() if isinstance(value, str)):
                continue
            try:
                project = _row_to_project(
                    row, len(projects) + 1, field_map, category_map, json_column
                )
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Row {row_number}: {exc}") from exc
            projects.append(project)
    return projects
