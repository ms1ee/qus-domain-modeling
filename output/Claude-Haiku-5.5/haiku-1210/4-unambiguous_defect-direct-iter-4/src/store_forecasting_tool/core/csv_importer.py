"""Bulk CSV import of store projects using src/data/template.csv as the reference template."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .paths import TEMPLATE_CSV
from .project_models import Project

FIELD_ALIASES: dict[str, list[str]] = {
    "name": ["name", "project_name", "store_name", "store"],
    "city": ["city"],
    "area": ["area", "region"],
    "business_circle_type": ["business_circle_type", "business_circle", "business_district_type",
                             "district_type", "circle_type"],
    "longitude": ["longitude", "lon", "lng"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "avg_price", "unit_price"],
    "daily_customers": ["daily_customers", "daily_traffic", "daily_exposure"],
    "conversion_rate": ["conversion_rate", "in_store_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "monthly_labor", "labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "promotion_cost"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment"],
    "platform_subsidy_rate": ["platform_subsidy_rate", "subsidy_rate"],
    "price_elasticity": ["price_elasticity", "elasticity"],
    "category_influence_factor": ["category_influence_factor"],
}

DEFAULT_VALUES: dict[str, Any] = {
    "city": "Unknown",
    "area": "Unknown",
    "business_circle_type": "residential",
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 35.0,
    "daily_customers": 500.0,
    "conversion_rate": 0.15,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.03,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 60000.0,
    "monthly_marketing_cost": 10000.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 800000.0,
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}

DEFAULT_CATEGORIES = {"main dish": 0.5, "drink": 0.2, "snack": 0.3}

STRING_FIELDS = {"city", "area", "business_circle_type"}
RATIO_FIELDS = {"conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
                "commission_rate", "platform_fee_rate", "platform_subsidy_rate"}

_CATEGORY_COLUMN = re.compile(
    r"^(?:category|cat)_(.+?)(?:_(?:ratio|proportion|share|pct|percent))?$")


def _normalize_column(name: Any) -> str:
    text = str(name).strip().lower()
    text = re.sub(r"[\s\-]+", "_", text)
    return text


def _first_value(record: dict[str, str], aliases: list[str]) -> str | None:
    for alias in aliases:
        value = record.get(alias, "")
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _to_number(raw: str, field: str, line_no: int, ratio: bool) -> float:
    text = raw.strip().replace(",", "").replace("元", "")
    is_percent = text.endswith("%")
    text = text.rstrip("%").strip()
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"Line {line_no}: field '{field}' expects a number, got {raw!r}") from exc
    if is_percent:
        return value / 100.0
    if ratio and 1 < value <= 100:
        return value / 100.0
    return value


def _parse_value(field: str, raw: str, line_no: int) -> Any:
    if field in STRING_FIELDS:
        return raw.strip()
    return _to_number(raw, field, line_no, ratio=field in RATIO_FIELDS)


def _parse_category_text(text: str, line_no: int) -> dict[str, float]:
    result: dict[str, float] = {}
    for part in re.split(r"[;|]", text):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2:
            raise ValueError(f"Line {line_no}: category entry {part!r} must look like 'name:ratio'")
        result[pieces[0].strip()] = _to_number(pieces[1], "categories", line_no, ratio=True)
    return result


def _extract_categories(record: dict[str, str], line_no: int) -> dict[str, float]:
    text = record.get("categories", "")
    if text and text.strip():
        text = text.strip()
        if text.startswith("{"):
            try:
                return {str(k): float(v) for k, v in json.loads(text).items()}
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Line {line_no}: invalid categories JSON") from exc
        return _parse_category_text(text, line_no)

    categories: dict[str, float] = {}
    for column, value in record.items():
        if column.endswith("influence_factor") or not str(value).strip():
            continue
        match = _CATEGORY_COLUMN.match(column)
        if match:
            name = match.group(1).replace("_", " ").strip()
            categories[name] = _to_number(str(value), column, line_no, ratio=True)
    return categories


def _row_to_project(record: dict[str, str], line_no: int) -> Project:
    data: dict[str, Any] = {}

    name = _first_value(record, FIELD_ALIASES["name"])
    if not name:
        raise ValueError(f"Line {line_no}: project name is required")
    data["name"] = name

    for field, default in DEFAULT_VALUES.items():
        raw = _first_value(record, FIELD_ALIASES[field])
        data[field] = default if raw is None else _parse_value(field, raw, line_no)

    categories = _extract_categories(record, line_no)
    data["categories"] = categories if categories else dict(DEFAULT_CATEGORIES)

    project = Project(**data)
    try:
        project.validate()
    except ValueError as exc:
        raise ValueError(f"Line {line_no}: {exc}") from exc
    return project


def import_projects_from_csv(csv_path: str | Path | None = None) -> list[Project]:
    """Import projects from a CSV file. Key metrics are extracted by column name."""
    path = Path(csv_path) if csv_path else TEMPLATE_CSV
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [_normalize_column(c) for c in df.columns]

    projects: list[Project] = []
    for idx, row in df.iterrows():
        record = {str(k): ("" if v is None else str(v)) for k, v in row.items()}
        if all(not value.strip() for value in record.values()):
            continue
        projects.append(_row_to_project(record, int(idx) + 2))
    return projects
