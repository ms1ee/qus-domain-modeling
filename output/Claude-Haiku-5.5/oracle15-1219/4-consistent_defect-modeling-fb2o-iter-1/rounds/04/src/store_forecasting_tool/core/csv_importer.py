"""Bulk import of store projects from CSV, using src/data/template.csv as the template."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from .project_models import Project
from .validation import check_project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

# project field -> accepted (normalized) header names
FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "district_type",
        "business_circle",
    ),
    "longitude": ("longitude", "lon", "lng"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "customer_unit_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "order_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

NUMERIC_REQUIRED: Tuple[str, ...] = (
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

CATEGORY_COLUMN_ALIASES: Tuple[str, ...] = ("categories", "category_composition")


@dataclass
class ImportResult:
    """Outcome of a bulk CSV import (a DataImport record)."""

    source_path: str
    status: str = "failed"
    projects: List[Project] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    key_metrics: List[Dict[str, object]] = field(default_factory=list)
    imported_at: datetime = field(default_factory=datetime.now)


def normalize_header(text: object) -> str:
    """Normalize a CSV header: lower case, underscores instead of spaces/hyphens."""
    return re.sub(r"[\s\-]+", "_", str(text).strip().lower())


def parse_number(text: object, field_name: str) -> float:
    """Parse a numeric string. Accepts percentages such as '30%' (returned as 0.3)."""
    raw = str(text).strip().replace(",", "")
    percent = raw.endswith("%")
    if percent:
        raw = raw[:-1].strip()
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"'{field_name}' value '{text}' is not a number") from None
    return value / 100.0 if percent else value


def _text(row: Dict[str, object], header_map: Dict[str, str], name: str, default: str = "") -> str:
    column = header_map.get(name)
    if column is None:
        return default
    value = str(row.get(column, "")).strip()
    return value or default


def _number(row: Dict[str, object], header_map: Dict[str, str], name: str,
            default: Optional[float] = None) -> float:
    text = _text(row, header_map, name, "")
    if text == "":
        if default is None:
            raise ValueError(f"'{name}' is empty")
        return float(default)
    return parse_number(text, name)


def _parse_categories(row: Dict[str, object], categories_column: Optional[str],
                      category_columns: List[str]) -> Dict[str, float]:
    raw: Dict[str, float] = {}
    if categories_column:
        text = str(row.get(categories_column, "")).strip()
        if text:
            if text.startswith("{"):
                try:
                    data = json.loads(text)
                except ValueError:
                    raise ValueError("categories JSON is malformed") from None
                for key, value in data.items():
                    raw[str(key).strip()] = parse_number(value, f"category {key}")
            else:
                for token in re.split(r"[;|]", text):
                    token = token.strip()
                    if not token:
                        continue
                    parts = re.split(r"[:=]", token)
                    if len(parts) != 2:
                        raise ValueError(f"category entry '{token}' must look like name:ratio")
                    raw[parts[0].strip()] = parse_number(parts[1], f"category {parts[0].strip()}")
    for column in category_columns:
        text = str(row.get(column, "")).strip()
        if text:
            name = column[len("category_"):].replace("_", " ")
            raw[name] = parse_number(text, column)
    raw = {name: value for name, value in raw.items() if value > 0}
    if not raw:
        raise ValueError("no positive category proportions found")
    total = sum(raw.values())
    return {name: value / total for name, value in raw.items()}


def _extract_key_metrics(project: Project) -> Dict[str, object]:
    return {
        "store": project.name,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "commission_rate": project.commission_rate,
        "monthly_rent": project.monthly_rent,
        "initial_investment": project.initial_investment,
    }


def _row_to_project(row: Dict[str, object], header_map: Dict[str, str],
                    categories_column: Optional[str], category_columns: List[str],
                    row_no: int) -> Project:
    name = _text(row, header_map, "name", f"store_row_{row_no}")
    numeric = {f: _number(row, header_map, f) for f in NUMERIC_REQUIRED}
    categories = _parse_categories(row, categories_column, category_columns)
    return Project(
        name=name,
        city=_text(row, header_map, "city"),
        area=_text(row, header_map, "area"),
        business_circle_type=_text(row, header_map, "business_circle_type", "unspecified"),
        longitude=_number(row, header_map, "longitude", 0.0),
        latitude=_number(row, header_map, "latitude", 0.0),
        categories=categories,
        avg_item_price=numeric["avg_item_price"],
        daily_customers=numeric["daily_customers"],
        conversion_rate=numeric["conversion_rate"],
        ingredient_cost_ratio=numeric["ingredient_cost_ratio"],
        packaging_cost_ratio=numeric["packaging_cost_ratio"],
        monthly_rent=numeric["monthly_rent"],
        monthly_labor_cost=numeric["monthly_labor_cost"],
        monthly_marketing_cost=numeric["monthly_marketing_cost"],
        commission_rate=numeric["commission_rate"],
        platform_fee_rate=numeric["platform_fee_rate"],
        initial_investment=numeric["initial_investment"],
    )


def import_csv(csv_path: object = TEMPLATE_PATH) -> ImportResult:
    """Import projects from a CSV file. Key metrics are extracted for each valid row."""
    path = Path(str(csv_path))
    result = ImportResult(source_path=str(path))
    if not path.exists():
        result.errors.append(f"file not found: {path}")
        return result
    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    except Exception as exc:  # pandas raises several exception types
        result.errors.append(f"cannot read CSV: {exc}")
        return result

    frame.columns = [normalize_header(c) for c in frame.columns]
    columns = list(frame.columns)

    header_map: Dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in columns:
                header_map[field_name] = alias
                break

    missing = [f for f in ("city",) + NUMERIC_REQUIRED if f not in header_map]
    categories_column = next((c for c in CATEGORY_COLUMN_ALIASES if c in columns), None)
    category_columns = [c for c in columns if c.startswith("category_")]
    if categories_column is None and not category_columns:
        missing.append("categories")
    if missing:
        result.errors.append(f"missing required columns: {', '.join(missing)}")
        return result

    for row_no, row in enumerate(frame.to_dict("records"), start=2):
        if all(str(v).strip() == "" for v in row.values()):
            continue
        try:
            project = _row_to_project(row, header_map, categories_column, category_columns, row_no)
        except ValueError as exc:
            result.errors.append(f"row {row_no}: {exc}")
            continue
        errors, warnings = check_project(project)
        if errors:
            result.errors.append(f"row {row_no}: " + "; ".join(errors))
            continue
        result.warnings.extend(f"row {row_no}: {w}" for w in warnings)
        result.projects.append(project)
        result.key_metrics.append(_extract_key_metrics(project))

    if not result.projects:
        result.status = "failed"
    elif result.errors:
        result.status = "partial"
    else:
        result.status = "success"
    return result
