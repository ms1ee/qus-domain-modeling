"""Bulk CSV import of store projects.

The template file ``src/data/template.csv`` defines the expected columns. Column
headers are normalised (lower case, spaces/hyphens -> underscores) and a set of
common aliases is accepted. Category ratios can be supplied either as a
``categories`` column (e.g. ``main:0.5;drink:0.3;snack:0.2`` or a JSON object)
or as one ``category_<name>`` column per category. Ratio values may be given as
fractions (0.25) or percentages (25% or 25).
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    TEMPLATE_CSV_PATH,
    Project,
)

NUMERIC_FIELDS = (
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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

REQUIRED_NUMERIC = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "initial_investment",
)

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)

DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}

ALIASES: Dict[str, str] = {
    "project_name": "name",
    "store_name": "name",
    "store": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "lat": "latitude",
    "price": "avg_item_price",
    "average_price": "avg_item_price",
    "daily_traffic": "daily_customers",
    "conversion": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
    "subsidy_rate": "platform_subsidy_rate",
    "elasticity": "price_elasticity",
    "category_influence": "category_influence_factor",
}


def _normalize_header(header: Any) -> str:
    text = re.sub(r"[\s\-]+", "_", str(header).strip().lower())
    return ALIASES.get(text, text)


def _parse_number(raw: Any) -> float:
    """Parse a number; supports thousands separators and trailing '%'."""
    if raw is None:
        raise ValueError("missing value")
    if isinstance(raw, (int, float)):
        value = float(raw)
        if math.isnan(value):
            raise ValueError("missing value")
        return value
    text = str(raw).strip().replace(",", "")
    if text == "" or text.lower() in ("nan", "none", "null"):
        raise ValueError("missing value")
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    value = float(text)
    if is_percent:
        value /= 100.0
    return value


def _is_blank(raw: Any) -> bool:
    return raw is None or str(raw).strip() == "" or str(raw).strip().lower() in ("nan", "none", "null")


def _parse_category_text(raw: str) -> Dict[str, float]:
    text = raw.strip()
    if text.startswith("{"):
        data = json.loads(text)
        return {str(k).strip(): _parse_number(v) for k, v in data.items()}
    result: Dict[str, float] = {}
    for part in re.split(r"[;,]", text):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2:
            raise ValueError(f"invalid category entry {part!r}; expected name:ratio")
        result[pieces[0].strip()] = _parse_number(pieces[1])
    return result


def _extract_categories(record: Dict[str, Any]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    raw = record.get("categories", "")
    if not _is_blank(raw):
        categories = _parse_category_text(str(raw))
    else:
        for column, value in record.items():
            if column.startswith("category_") and not _is_blank(value):
                categories[column[len("category_"):]] = _parse_number(value)
    categories = {k: v for k, v in categories.items() if k}
    if not categories:
        return {"general": 1.0}
    total = sum(categories.values())
    if total > 1.5:  # percentages such as 50, 30, 20
        categories = {k: v / 100.0 for k, v in categories.items()}
        total = sum(categories.values())
    if total > 0 and abs(total - 1.0) > 0.001:
        categories = {k: v / total for k, v in categories.items()}
    return categories


def _row_to_project(record: Dict[str, Any], row_no: int, used_names: Set[str]) -> Project:
    def text(key: str, default: str) -> str:
        raw = record.get(key, "")
        value = "" if _is_blank(raw) else str(raw).strip()
        return value if value else default

    name = text("name", f"store_{row_no - 1}")
    if name in used_names:
        name = f"{name}_{row_no}"

    kwargs: Dict[str, Any] = {
        "name": name,
        "city": text("city", "Unknown"),
        "area": text("area", "Unknown"),
        "business_circle_type": text("business_circle_type", "other"),
    }

    for field in NUMERIC_FIELDS:
        raw = record.get(field, "")
        if _is_blank(raw):
            if field in REQUIRED_NUMERIC:
                raise ValueError(f"'{field}' is required")
            kwargs[field] = DEFAULTS[field]
            continue
        try:
            value = _parse_number(raw)
        except ValueError as exc:
            raise ValueError(f"'{field}' must be numeric, got {raw!r}") from exc
        if field in RATIO_FIELDS and 1.0 < value <= 100.0:
            value /= 100.0
        kwargs[field] = value

    try:
        kwargs["categories"] = _extract_categories(record)
    except (ValueError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid categories: {exc}") from exc

    try:
        project = Project(**kwargs)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    used_names.add(project.name)
    return project


def import_projects_from_csv(path: Optional[Union[str, Path]] = None) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns ``(projects, errors)``: valid projects, and human-readable messages
    for rows that could not be imported (those rows are skipped).
    """
    csv_path = Path(path) if path else TEMPLATE_CSV_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_header(column) for column in frame.columns]

    projects: List[Project] = []
    errors: List[str] = []
    used_names: Set[str] = set()
    for row_index, record in enumerate(frame.to_dict(orient="records")):
        row_no = row_index + 2  # header occupies line 1
        try:
            projects.append(_row_to_project(record, row_no, used_names))
        except ValueError as exc:
            errors.append(f"row {row_no}: {exc}")
    return projects, errors
