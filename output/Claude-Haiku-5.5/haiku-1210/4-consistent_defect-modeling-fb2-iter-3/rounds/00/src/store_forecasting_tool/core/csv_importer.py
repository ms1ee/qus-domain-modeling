"""Bulk CSV import of project parameters.

src/data/template.csv is the import template. Column names are matched after
normalization (lower case, spaces and hyphens replaced by underscores).
Category proportions may be given either as columns named category_<name>
or as a single 'categories' column formatted as name:ratio;name:ratio.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Union

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    SRC_DIR,
    Project,
    parse_category_string,
)

TEMPLATE_PATH = SRC_DIR / "data" / "template.csv"

REQUIRED_TEXT = ("city", "area", "business_circle_type")
REQUIRED_NUMERIC = (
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
OPTIONAL_NUMERIC = {
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE,
}
CATEGORY_COLUMN_PREFIX = "category_"
NON_CATEGORY_COLUMNS = ("category_influence_factor",)


@dataclass
class DataImport:
    source_file_path: str
    imported_at: datetime
    template_path: str


def _normalize_column(name: object) -> str:
    return str(name).strip().lower().replace(" ", "_").replace("-", "_")


def _read_frame(path: Path) -> pd.DataFrame:
    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="gbk")
    frame.columns = [_normalize_column(c) for c in frame.columns]
    return frame


def _to_float(raw: object, key: str, row_number: int) -> float:
    text = str(raw).strip()
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"Row {row_number}: column '{key}' must be numeric, got '{text}'")


def _categories_from_row(row: pd.Series, row_number: int) -> dict:
    category_columns = [
        c for c in row.index
        if c.startswith(CATEGORY_COLUMN_PREFIX) and c not in NON_CATEGORY_COLUMNS
    ]
    categories = {}
    for column in category_columns:
        raw = str(row[column]).strip()
        if not raw:
            continue
        name = column[len(CATEGORY_COLUMN_PREFIX):]
        categories[name] = _to_float(raw, column, row_number)
    if categories:
        return categories
    text = str(row["categories"]).strip() if "categories" in row.index else ""
    if not text:
        raise ValueError(f"Row {row_number}: no category proportions found")
    try:
        return parse_category_string(text)
    except ValueError as exc:
        raise ValueError(f"Row {row_number}: {exc}")


def _row_to_project(row: pd.Series, index: int) -> Project:
    row_number = index + 1
    values = {}
    for key in REQUIRED_TEXT:
        values[key] = str(row[key]).strip()
    for key in REQUIRED_NUMERIC:
        values[key] = _to_float(row[key], key, row_number)
    for key, default in OPTIONAL_NUMERIC.items():
        raw = str(row[key]).strip() if key in row.index else ""
        values[key] = _to_float(raw, key, row_number) if raw else default
    raw_name = str(row["name"]).strip() if "name" in row.index else ""
    name = raw_name or f"imported_store_{row_number}"
    categories = _categories_from_row(row, row_number)
    return Project(name=name, categories=categories, **values)


def import_projects_from_csv(csv_path: Union[str, Path]) -> List[Project]:
    """Import every data row of a CSV file as a Project, extracting key metrics."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = _read_frame(path)
    missing = [c for c in REQUIRED_TEXT + REQUIRED_NUMERIC if c not in frame.columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")
    projects = []
    for index, (_, row) in enumerate(frame.iterrows()):
        projects.append(_row_to_project(row, index))
    if not projects:
        raise ValueError("CSV file contains no data rows")
    return projects


def import_project_from_csv(csv_path: Union[str, Path]) -> Project:
    """Import the first data row of a CSV file as a Project."""
    return import_projects_from_csv(csv_path)[0]


def build_data_import(csv_path: Union[str, Path], template_path: Union[str, Path] = TEMPLATE_PATH) -> DataImport:
    """Create an import record describing a CSV import."""
    return DataImport(
        source_file_path=str(csv_path),
        imported_at=datetime.now(),
        template_path=str(template_path),
    )
