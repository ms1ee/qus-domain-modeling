"""Bulk CSV import of store projects, using src/data/template.csv as the template."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from .paths import TEMPLATE_CSV_PATH
from .project_models import Project, parse_categories_text
from .validation import validate_project

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name", "store", "project"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "district_type",
        "circle_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "unit_price", "average_price", "avg_price", "customer_unit_price"),
    "daily_customers": ("daily_customers", "daily_passenger_flow", "passenger_flow", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "instore_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labour_cost", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity_coefficient": ("price_elasticity_coefficient", "price_elasticity"),
    "category_influence_factor": ("category_influence_factor", "influence_factor"),
}

# field -> default value; None means the field is required
NUMERIC_DEFAULTS: dict[str, Optional[float]] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": None,
    "daily_customers": None,
    "conversion_rate": None,
    "ingredient_cost_ratio": 0.0,
    "packaging_cost_ratio": 0.0,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "platform_subsidy_rate": 0.05,
    "price_elasticity_coefficient": 1.5,
    "category_influence_factor": 1.0,
}

# Ratio fields given as percentages (e.g. 30 meaning 30%) are converted to ratios.
RATIO_FIELDS: frozenset[str] = frozenset(
    {
        "conversion_rate",
        "ingredient_cost_ratio",
        "packaging_cost_ratio",
        "commission_rate",
        "platform_fee_rate",
        "platform_subsidy_rate",
    }
)

TEXT_FIELDS: tuple[str, ...] = ("name", "city", "area", "business_circle_type")
CATEGORY_PREFIX = "category_"
CATEGORIES_COLUMNS: frozenset[str] = frozenset({"categories", "category_mix", "category_proportions"})


@dataclass
class CSVImportJob:
    """Result of one CSV import run."""

    source_file_path: str
    status: str = "pending"
    imported_record_count: int = 0
    errors: list[str] = field(default_factory=list)
    projects: list[Project] = field(default_factory=list)


def normalize_header(header: Any) -> str:
    """Normalise a CSV header: lower case, underscores instead of spaces/hyphens."""
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _build_alias_map() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for canonical, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            mapping.setdefault(alias, canonical)
    return mapping


def _parse_number(text: str) -> float:
    cleaned = str(text).strip().replace(",", "")
    is_percent = cleaned.endswith("%")
    number = float(cleaned.rstrip("%"))
    return number / 100.0 if is_percent else number


def _normalize_ratio(field_name: str, value: float) -> float:
    if field_name in RATIO_FIELDS and 1.0 < value <= 100.0:
        return value / 100.0
    return value


def _map_columns(columns: list[str]) -> tuple[dict[str, str], dict[str, str], Optional[str]]:
    alias_map = _build_alias_map()
    canonical_columns: dict[str, str] = {}
    category_columns: dict[str, str] = {}
    categories_column: Optional[str] = None
    for column in columns:
        key = normalize_header(column)
        if key in alias_map:
            canonical_columns.setdefault(alias_map[key], column)
        elif key in CATEGORIES_COLUMNS:
            categories_column = column
        elif key.startswith(CATEGORY_PREFIX) and "influence" not in key and len(key) > len(CATEGORY_PREFIX):
            category_columns[key[len(CATEGORY_PREFIX):]] = column
    return canonical_columns, category_columns, categories_column


def _collect_categories(
    row: pd.Series,
    category_columns: dict[str, str],
    categories_column: Optional[str],
) -> dict[str, float]:
    categories: dict[str, float] = {}
    for name, column in category_columns.items():
        raw = str(row[column]).strip()
        if not raw or raw.lower() in ("nan", "none"):
            continue
        categories[name] = _parse_number(raw)
    if not categories and categories_column is not None:
        categories = parse_categories_text(row[categories_column])
    return categories


def _row_to_project(
    row: pd.Series,
    canonical_columns: dict[str, str],
    category_columns: dict[str, str],
    categories_column: Optional[str],
    index: int,
) -> Project:
    def cell(field_name: str) -> str:
        column = canonical_columns.get(field_name)
        if column is None:
            return ""
        value = row[column]
        return "" if value is None else str(value).strip()

    text_values = {name: cell(name) for name in TEXT_FIELDS}
    if not text_values["name"]:
        text_values["name"] = f"store_{index}"
    if not text_values["business_circle_type"]:
        text_values["business_circle_type"] = "unknown"

    numeric: dict[str, float] = {}
    for field_name, default in NUMERIC_DEFAULTS.items():
        raw = cell(field_name)
        if raw == "" or raw.lower() in ("nan", "none", "null"):
            if default is None:
                raise ValueError(f"missing required field '{field_name}'")
            numeric[field_name] = default
            continue
        try:
            number = _parse_number(raw)
        except ValueError as exc:
            raise ValueError(f"field '{field_name}' is not numeric: {raw!r}") from exc
        numeric[field_name] = _normalize_ratio(field_name, number)

    categories = _collect_categories(row, category_columns, categories_column)
    project = Project(
        name=text_values["name"],
        city=text_values["city"],
        area=text_values["area"],
        business_circle_type=text_values["business_circle_type"],
        longitude=numeric["longitude"],
        latitude=numeric["latitude"],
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
    project.platform_subsidy_rate = numeric["platform_subsidy_rate"]
    project.price_elasticity_coefficient = numeric["price_elasticity_coefficient"]
    project.category_influence_factor = numeric["category_influence_factor"]
    return project


def run_csv_import(csv_path: str | Path | None = None) -> CSVImportJob:
    """Import store projects from a CSV file.

    Columns are matched by normalised header names (see ``FIELD_ALIASES``).
    Category proportions come from ``category_<name>`` columns or a
    ``categories`` column such as ``"Coffee:0.4;Tea:0.6"``.
    Rows that fail parsing or range validation are reported and skipped.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    job = CSVImportJob(source_file_path=str(path))
    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except Exception as exc:  # noqa: BLE001 - report any reading problem to the user
        job.status = "failed"
        job.errors.append(f"cannot read CSV file: {exc}")
        return job

    if frame.empty:
        job.status = "failed"
        job.errors.append("CSV file contains no data rows")
        return job

    canonical_columns, category_columns, categories_column = _map_columns(list(frame.columns))
    if "avg_item_price" not in canonical_columns or "daily_customers" not in canonical_columns:
        job.status = "failed"
        job.errors.append("CSV must contain avg_item_price and daily_customers columns")
        return job

    for position, (_, row) in enumerate(frame.iterrows(), start=1):
        line_no = position + 1  # header is line 1
        try:
            project = _row_to_project(row, canonical_columns, category_columns, categories_column, position)
        except (ValueError, KeyError) as exc:
            job.errors.append(f"Row {line_no}: {exc}")
            continue
        problems = validate_project(project)
        if problems:
            job.errors.append(f"Row {line_no}: " + "; ".join(problems))
            continue
        job.projects.append(project)

    job.imported_record_count = len(job.projects)
    if not job.projects:
        job.status = "failed"
    elif job.errors:
        job.status = "completed_with_errors"
    else:
        job.status = "completed"
    return job
