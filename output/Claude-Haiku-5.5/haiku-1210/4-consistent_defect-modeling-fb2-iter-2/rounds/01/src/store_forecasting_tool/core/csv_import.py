"""Bulk project import from CSV, using src/data/template.csv as the template."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple, Union

import pandas as pd

from .project_models import (
    CORE_FIELDS,
    DEFAULT_VALUES,
    NUMERIC_FIELDS,
    Project,
    is_valid_project_name,
    parse_category_string,
    validate_project,
)

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
TEMPLATE_PATH = DATA_DIR / "template.csv"

# Accepted alternative column names for text fields.
_TEXT_ALIASES = {
    "name": ("name", "project_name", "store_name"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type",
                             "business district type", "district_type"),
}


def _first(record: Dict[str, str], keys) -> str:
    for key in keys:
        value = record.get(key, "")
        if value != "":
            return value
    return ""


def _number(record: Dict[str, str], field: str, row_no: int) -> float:
    raw = record.get(field, "")
    if raw == "":
        return float(DEFAULT_VALUES[field])
    text = raw.strip()
    try:
        if text.endswith("%"):
            return float(text[:-1]) / 100.0
        return float(text)
    except ValueError as exc:
        raise ValueError(f"row {row_no}: '{field}' is not numeric ({raw})") from exc


def _row_to_project(record: Dict[str, str], category_columns: Dict[str, str],
                    row_no: int) -> Project:
    name = _first(record, _TEXT_ALIASES["name"]) or f"project_{row_no}"
    if not is_valid_project_name(name):
        raise ValueError(f"row {row_no}: illegal project name '{name}'")

    categories: Dict[str, float] = {}
    if record.get("categories", ""):
        categories = parse_category_string(record["categories"])
    for lower_col, original_col in category_columns.items():
        raw = record.get(lower_col, "")
        if raw != "":
            value = raw.strip()
            categories[original_col[len("category_"):]] = (
                float(value[:-1]) / 100.0 if value.endswith("%") else float(value))

    numeric = {field: _number(record, field, row_no) for field in NUMERIC_FIELDS}
    project = Project(
        name=name,
        city=_first(record, _TEXT_ALIASES["city"]),
        area=_first(record, _TEXT_ALIASES["area"]),
        business_circle_type=_first(record, _TEXT_ALIASES["business_circle_type"]),
        categories=categories,
        **numeric,
    )
    for optional in ("platform_subsidy_rate", "price_elasticity", "category_influence_factor"):
        if record.get(optional, "") != "":
            setattr(project, optional, float(record[optional]))
    return project


def import_csv(source: Union[str, Path]) -> Tuple[List[Project], str]:
    """Import projects from a CSV file.

    Column names match the Project attribute names (case-insensitive). A
    'categories' column with 'Name:ratio;Name:ratio' or 'category_<name>'
    columns provide the category composition. Missing numeric values fall
    back to typical defaults. Returns (projects, status message).
    """
    path = Path(source)
    if not path.exists():
        return [], f"FAILED: file not found: {path}"
    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    except Exception as exc:  # pandas raises several exception types
        return [], f"FAILED: cannot read CSV ({exc})"
    if frame.empty:
        return [], "FAILED: CSV contains no data rows"

    original_columns = [str(c).strip() for c in frame.columns]
    frame.columns = [c.lower() for c in original_columns]
    category_columns = {
        lower: orig for lower, orig in zip(frame.columns, original_columns)
        if lower.startswith("category_")
    }

    projects: List[Project] = []
    failed = 0
    with_errors = 0
    for idx, row in frame.iterrows():
        record = {str(k): ("" if v is None else str(v).strip()) for k, v in row.items()}
        row_no = int(idx) + 1
        try:
            project = _row_to_project(record, category_columns, row_no)
        except ValueError:
            failed += 1
            continue
        if any(msg.startswith("ERROR") for msg in validate_project(project)):
            with_errors += 1
        projects.append(project)

    if not projects:
        return [], f"FAILED: no valid rows in {path.name} ({failed} rows rejected)"
    status = (f"SUCCESS: imported {len(projects)} project(s) from {path.name}; "
              f"{with_errors} with validation errors; {failed} rows rejected")
    return projects, status
