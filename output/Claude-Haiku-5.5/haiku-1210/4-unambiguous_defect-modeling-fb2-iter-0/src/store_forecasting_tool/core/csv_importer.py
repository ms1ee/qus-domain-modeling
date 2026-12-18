"""Bulk import of projects from CSV files using src/data/template.csv as the template."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Union

import pandas as pd

from .project_io import TEMPLATE_PATH
from .project_models import Project

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
NUMBER_FIELDS = (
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
)
OPTIONAL_NUMBER_FIELDS: Dict[str, float] = {
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}
CATEGORY_PREFIX = "category_"

COLUMN_ALIASES = {
    "store_name": "name",
    "store": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "business_circle": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "avg_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_customer_exposure": "daily_customers",
}


@dataclass
class CSVImportRecord:
    """Status of one CSV import operation."""

    source_file_path: str
    template_path: str
    imported_at: datetime = field(default_factory=datetime.now)
    status: str = "pending"
    imported_count: int = 0
    messages: List[str] = field(default_factory=list)


def _normalize_column(column: object) -> str:
    text = str(column).strip().lower().replace(" ", "_").replace("-", "_")
    return COLUMN_ALIASES.get(text, text)


def _is_blank(value: object) -> bool:
    return value is None or (isinstance(value, float) and pd.isna(value)) or str(value).strip() == ""


def _to_float(value: object, key: str) -> float:
    text = str(value).strip().replace(",", "")
    try:
        if text.endswith("%"):
            return float(text[:-1]) / 100.0
        return float(text)
    except ValueError as exc:
        raise ValueError(f"'{key}' is not numeric: {value}") from exc


def _text(row: pd.Series, key: str) -> str:
    value = row.get(key)
    if _is_blank(value):
        raise ValueError(f"missing value for '{key}'")
    return str(value).strip()


def _number(row: pd.Series, key: str, default: object = None) -> float:
    value = row.get(key)
    if _is_blank(value):
        if default is None:
            raise ValueError(f"missing value for '{key}'")
        return float(default)  # type: ignore[arg-type]
    return _to_float(value, key)


def _build_project(row: pd.Series, columns: List[str]) -> Project:
    categories: Dict[str, float] = {}
    for column in columns:
        if column.startswith(CATEGORY_PREFIX) and not _is_blank(row.get(column)):
            categories[column[len(CATEGORY_PREFIX):]] = _to_float(row.get(column), column)
    if not categories:
        raise ValueError("no category proportions found")
    total = sum(categories.values())
    if total > 1.5:  # percentages such as 50 / 30 / 20
        categories = {k: v / 100.0 for k, v in categories.items()}

    kwargs: Dict[str, object] = {name: _text(row, name) for name in TEXT_FIELDS}
    for name in NUMBER_FIELDS:
        kwargs[name] = _number(row, name)
    for name, default in OPTIONAL_NUMBER_FIELDS.items():
        kwargs[name] = _number(row, name, default)
    return Project(categories=categories, **kwargs)  # type: ignore[arg-type]


def import_projects_from_csv(
    csv_path: Union[str, Path],
    template_path: Union[str, Path] = TEMPLATE_PATH,
) -> Tuple[List[Project], CSVImportRecord]:
    """Import projects from a CSV file.

    Returns ``(projects, record)``. ``record.status`` is ``success``,
    ``partial`` (some rows skipped) or ``failed``.
    """
    record = CSVImportRecord(str(csv_path), str(template_path))
    source = Path(csv_path)
    if not source.exists():
        record.status = "failed"
        record.messages.append(f"CSV file not found: {csv_path}")
        return [], record

    try:
        frame = pd.read_csv(source, dtype=str, encoding="utf-8-sig")
    except (pd.errors.ParserError, UnicodeDecodeError, ValueError) as exc:
        record.status = "failed"
        record.messages.append(f"Unable to read CSV: {exc}")
        return [], record

    frame.columns = [_normalize_column(c) for c in frame.columns]
    columns = list(frame.columns)

    template = Path(template_path)
    if template.exists():
        try:
            template_columns = [_normalize_column(c) for c in pd.read_csv(template, nrows=0, encoding="utf-8-sig").columns]
            missing_vs_template = [c for c in template_columns if c not in columns and c.startswith(CATEGORY_PREFIX)]
            if missing_vs_template:
                record.messages.append(
                    "Columns defined in template but absent from source: " + ", ".join(missing_vs_template)
                )
        except (pd.errors.ParserError, UnicodeDecodeError, ValueError):
            record.messages.append("Template could not be read; using built-in column rules")

    required = list(TEXT_FIELDS) + list(NUMBER_FIELDS)
    missing = [c for c in required if c not in columns]
    if missing:
        record.status = "failed"
        record.messages.append("Missing required columns: " + ", ".join(missing))
        return [], record

    projects: List[Project] = []
    for index, row in frame.iterrows():
        line_no = int(index) + 2  # header is line 1
        try:
            projects.append(_build_project(row, columns))
        except ValueError as exc:
            record.messages.append(f"row {line_no}: {exc}")

    if not projects:
        record.status = "failed"
    elif record.messages and any(m.startswith("row ") for m in record.messages):
        record.status = "partial"
    else:
        record.status = "success"
    record.imported_count = len(projects)
    record.imported_at = datetime.now()
    return projects, record
