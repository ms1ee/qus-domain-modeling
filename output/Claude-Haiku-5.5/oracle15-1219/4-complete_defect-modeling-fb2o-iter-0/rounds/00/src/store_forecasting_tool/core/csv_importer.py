"""Bulk CSV import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from .project_models import Project

RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
}

TEXT_FIELDS = ("city", "area", "business_circle_type")

DEFAULTS: Dict[str, object] = {
    "city": "",
    "area": "",
    "business_circle_type": "street",
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 35.0,
    "daily_customers": 1000.0,
    "conversion_rate": 0.25,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 25000.0,
    "monthly_labor_cost": 45000.0,
    "monthly_marketing_cost": 6000.0,
    "commission_rate": 0.15,
    "platform_fee_rate": 0.006,
    "initial_investment": 600000.0,
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
    "operating_days": 30,
    "categories": {"main meal": 0.6, "drink": 0.25, "snack": 0.15},
}

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "store_name", "project_name", "store", "project"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "district_type",
        "business_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "categories": ("categories", "category_composition", "category_proportions"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "customer_unit_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "daily_traffic", "exposure"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "ingredient_cost"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio", "packaging_cost"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "subsidy_rate": ("subsidy_rate", "platform_subsidy_rate"),
    "price_elasticity": ("price_elasticity", "price_elasticity_coefficient"),
    "category_influence_factor": ("category_influence_factor",),
    "operating_days": ("operating_days", "days_per_month"),
}


@dataclass
class ImportResult:
    """Result of a bulk CSV import."""

    file_path: str
    imported_at: str
    projects: List[Project] = field(default_factory=list)
    skipped_rows: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def record_count(self) -> int:
        return len(self.projects)


def _normalize_column(column: object) -> str:
    return str(column).strip().lower().replace(" ", "_").replace("-", "_")


def _find_column(columns: List[str], aliases: tuple) -> Optional[str]:
    for alias in aliases:
        if alias in columns:
            return alias
    return None


def _parse_number(raw: str, field_name: str) -> float:
    text = str(raw).strip().replace(",", "")
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"{field_name} is not numeric: {raw!r}") from exc
    if is_percent:
        return value / 100.0
    if field_name in RATIO_FIELDS and value > 1.0:
        return value / 100.0
    return value


def _normalize_categories(categories: Dict[str, float]) -> Dict[str, float]:
    total = sum(categories.values())
    if total > 1.5:  # values given as percentages, e.g. 60 / 25 / 15
        return {name: value / 100.0 for name, value in categories.items()}
    return categories


def _parse_categories(raw: str) -> Dict[str, float]:
    text = str(raw).strip()
    if not text:
        return {}
    categories: Dict[str, float] = {}
    if text.startswith("{"):
        data = json.loads(text)
        for name, value in data.items():
            categories[str(name).strip()] = _parse_number(str(value), "categories")
    else:
        for part in re.split(r"[;|]", text):
            part = part.strip()
            if not part:
                continue
            separator = ":" if ":" in part else "="
            if separator not in part:
                raise ValueError(f"invalid category entry {part!r}")
            name, value = part.rsplit(separator, 1)
            categories[name.strip()] = _parse_number(value, "categories")
    return _normalize_categories(categories)


def _raw_value(row: Dict[str, object], column_map: Dict[str, str], field_name: str) -> Optional[str]:
    column = column_map.get(field_name)
    if column is None:
        return None
    value = row.get(column)
    return "" if value is None else str(value)


def _row_to_project(
    row: Dict[str, object],
    column_map: Dict[str, str],
    category_columns: Dict[str, str],
) -> Project:
    name = (_raw_value(row, column_map, "name") or "").strip()
    if not name:
        raise ValueError("missing project name")

    values: Dict[str, object] = {}
    for field_name in TEXT_FIELDS:
        raw = (_raw_value(row, column_map, field_name) or "").strip()
        values[field_name] = raw or str(DEFAULTS[field_name])

    for field_name, default in DEFAULTS.items():
        if field_name in ("categories",) or field_name in TEXT_FIELDS:
            continue
        raw = _raw_value(row, column_map, field_name)
        if raw is None or raw.strip() == "":
            values[field_name] = default
        else:
            values[field_name] = _parse_number(raw, field_name)

    categories: Dict[str, float] = {}
    raw_categories = _raw_value(row, column_map, "categories")
    if raw_categories and raw_categories.strip():
        categories = _parse_categories(raw_categories)
    if not categories and category_columns:
        for column, category_name in category_columns.items():
            cell = row.get(column)
            if cell is None or str(cell).strip() == "":
                continue
            categories[category_name] = _parse_number(str(cell), category_name)
        categories = _normalize_categories(categories)
    if not categories:
        categories = dict(DEFAULTS["categories"])  # type: ignore[arg-type]

    operating_days = int(float(values.pop("operating_days")))  # type: ignore[arg-type]
    return Project(
        name=name,
        categories=categories,
        operating_days=operating_days,
        **values,  # type: ignore[arg-type]
    )


def import_projects_from_csv(file_path) -> ImportResult:
    """Import store projects from a CSV file.

    Column names are matched case-insensitively against the project parameter
    names (and common aliases). Categories may be given in a ``categories``
    column (``name:ratio;name:ratio`` or JSON) or in ``category_<name>`` columns.
    Key metrics such as revenue-driving parameters and cost parameters are
    extracted automatically. Rows without a project name are skipped.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="gbk")

    frame.columns = [_normalize_column(col) for col in frame.columns]
    columns = list(frame.columns)

    column_map: Dict[str, str] = {}
    warnings: List[str] = []
    for field_name, aliases in FIELD_ALIASES.items():
        found = _find_column(columns, aliases)
        if found is not None:
            column_map[field_name] = found
        elif field_name != "categories" and field_name in DEFAULTS:
            warnings.append(f"column for '{field_name}' not found; default value used")

    if "name" not in column_map:
        raise ValueError("CSV must contain a project name column (e.g. 'name')")

    category_columns: Dict[str, str] = {}
    for column in columns:
        if column.startswith("category_") and column != "category_influence_factor":
            category_columns[column] = column[len("category_"):].replace("_", " ")

    result = ImportResult(
        file_path=str(path),
        imported_at=datetime.now().isoformat(timespec="seconds"),
        warnings=warnings,
    )

    records = frame.to_dict(orient="records")
    for index, row in enumerate(records, start=2):
        try:
            project = _row_to_project(row, column_map, category_columns)
        except (ValueError, json.JSONDecodeError) as exc:
            result.skipped_rows.append(f"row {index}: {exc}")
            continue
        result.projects.append(project)

    return result
