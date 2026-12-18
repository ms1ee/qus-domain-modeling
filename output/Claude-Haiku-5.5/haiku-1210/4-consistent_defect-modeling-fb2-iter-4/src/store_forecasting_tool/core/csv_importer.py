"""Bulk CSV import of store projects using src/data/template.csv as the template.

Column matching is case-insensitive and tolerant of spaces/punctuation. Column
names must match Project field names (or a known alias). Category proportions are
read from columns named ``category_<name>`` (or ``cat_<name>``), or from a single
``categories`` column holding a JSON object. Rate fields given as percentages
(e.g. ``30`` or ``30%``) are converted to decimals automatically.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from .paths import TEMPLATE_CSV_PATH
from .project_models import ENTRY_ORDER, TEXT_FIELDS, Project
from .validation import validate_project

COLUMN_ALIASES = {
    "business_district_type": "business_circle_type",
    "district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "region": "area",
    "lon": "longitude",
    "lng": "longitude",
    "lat": "latitude",
    "avg_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "average_price": "avg_item_price",
    "daily_customers_exposed": "daily_customers",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "monthly_labour_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
}
RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
CATEGORY_PREFIXES = ("category_", "cat_")


def _normalize_column(column: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(column).strip().lower()).strip("_")


def _read_frame(path: Path) -> pd.DataFrame:
    last_error: Optional[Exception] = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"cannot decode CSV file {path}: {last_error}")


def _map_columns(columns: List[str]) -> Tuple[Dict[str, str], Dict[str, str], Optional[str]]:
    canonical: Dict[str, str] = {}
    category_columns: Dict[str, str] = {}
    json_column: Optional[str] = None
    for original in columns:
        key = _normalize_column(original)
        if key == "categories":
            json_column = original
            continue
        prefix = next((p for p in CATEGORY_PREFIXES if key.startswith(p) and len(key) > len(p)), None)
        if prefix is not None:
            category_columns[key[len(prefix):]] = original
            continue
        key = COLUMN_ALIASES.get(key, key)
        if key in ENTRY_ORDER and key not in canonical:
            canonical[key] = original
    return canonical, category_columns, json_column


def _parse_number(raw: str, label: str, is_rate: bool) -> float:
    text = str(raw).strip()
    if text == "":
        raise ValueError(f"{label} is empty")
    has_percent = text.endswith("%")
    cleaned = text.rstrip("%").replace(",", "").strip()
    try:
        value = float(cleaned)
    except ValueError:
        raise ValueError(f"{label} is not a number: {raw!r}")
    if has_percent or (is_rate and value > 1):
        value /= 100.0
    return value


def _parse_categories(row, category_columns: Dict[str, str], json_column: Optional[str]) -> Dict[str, float]:
    result: Dict[str, float] = {}
    if json_column is not None:
        text = str(row[json_column]).strip()
        if text:
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"categories is not valid JSON: {exc}")
            result.update({str(k).strip(): float(v) for k, v in dict(parsed).items()})
    for name, column in category_columns.items():
        raw = str(row[column]).strip()
        if raw == "":
            continue
        result[name] = _parse_number(raw, f"category '{name}'", is_rate=True)
    if not result:
        raise ValueError("no category proportions found")
    total = sum(result.values())
    if total <= 0:
        raise ValueError("category proportions must be positive")
    return {k: v / total for k, v in result.items()}


def _row_to_project(row, canonical: Dict[str, str], category_columns: Dict[str, str],
                    json_column: Optional[str]) -> Project:
    values: Dict[str, object] = {}
    for field in ENTRY_ORDER:
        if field == "categories":
            continue
        column = canonical.get(field)
        if column is None:
            raise ValueError(f"missing column for '{field}'")
        raw = str(row[column]).strip()
        if field in TEXT_FIELDS:
            if not raw:
                raise ValueError(f"'{field}' is empty")
            values[field] = raw
        else:
            values[field] = _parse_number(raw, field, is_rate=field in RATE_FIELDS)
    values["categories"] = _parse_categories(row, category_columns, json_column)
    return Project(**values)


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Args:
        csv_path: CSV path; defaults to src/data/template.csv.

    Returns:
        (projects, errors): successfully imported and validated projects, and
        human-readable messages for rejected rows.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = _read_frame(path)
    canonical, category_columns, json_column = _map_columns([str(c) for c in frame.columns])

    missing = [f for f in ENTRY_ORDER if f != "categories" and f not in canonical]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")
    if not category_columns and json_column is None:
        raise ValueError("CSV has no category columns (expected category_<name> or categories)")

    projects: List[Project] = []
    errors: List[str] = []
    for index, row in frame.iterrows():
        line_no = int(index) + 2  # header is line 1
        try:
            project = _row_to_project(row, canonical, category_columns, json_column)
        except (ValueError, TypeError, KeyError) as exc:
            errors.append(f"line {line_no}: {exc}")
            continue
        problems, _ = validate_project(project)
        if problems:
            errors.append(f"line {line_no}: " + "; ".join(problems))
            continue
        projects.append(project)
    return projects, errors
