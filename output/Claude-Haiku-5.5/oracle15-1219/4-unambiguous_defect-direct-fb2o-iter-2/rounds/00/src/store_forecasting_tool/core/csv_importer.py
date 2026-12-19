"""Bulk import of projects from CSV files using src/data/template.csv as the template."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .project_models import (
    NUMERIC_FIELDS,
    RATIO_FIELDS,
    TEXT_FIELDS,
    Project,
    normalise_ratio,
    parse_categories,
)

CSV_TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

_DEFAULT_PROJECT = Project(name="__defaults__").to_dict()
_CATEGORY_PREFIXES = ("category_", "cat_")


def _clean_column(column: Any) -> str:
    return str(column).strip().lower().replace(" ", "_").replace("-", "_")


def _parse_number(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return float(value)
    text = str(value).strip().replace(",", "")
    if not text or text.lower() in ("nan", "none", "null", "-"):
        return None
    is_percent = text.endswith("%")
    text = text.rstrip("%").strip()
    try:
        number = float(text)
    except ValueError as exc:
        raise ValueError(f"Cannot parse numeric value '{value}'.") from exc
    if is_percent:
        number /= 100.0
    return number


def _parse_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value).strip()


def _row_to_project(row: Dict[str, Any]) -> Optional[Project]:
    name = _parse_text(row.get("name"))
    if not name:
        return None

    values: Dict[str, Any] = {}
    for key in NUMERIC_FIELDS:
        number = _parse_number(row.get(key))
        values[key] = _DEFAULT_PROJECT[key] if number is None else number
    for key in RATIO_FIELDS:
        values[key] = normalise_ratio(values[key])

    for key in TEXT_FIELDS:
        if key == "name":
            continue
        text = _parse_text(row.get(key))
        values[key] = text if text else _DEFAULT_PROJECT[key]

    categories: Dict[str, float] = {}
    for column, raw in row.items():
        for prefix in _CATEGORY_PREFIXES:
            if column.startswith(prefix) and len(column) > len(prefix):
                number = _parse_number(raw)
                if number is not None and number > 0:
                    categories[column[len(prefix):]] = normalise_ratio(number)
                break
    if "categories" in row:
        text = _parse_text(row.get("categories"))
        if text:
            categories.update(parse_categories(text))

    return Project(name=name, categories=categories, **values)


def import_projects_from_csv(path: Optional[str] = None) -> List[Project]:
    """Import projects from a CSV file.

    Column names are normalised (lower case, spaces to underscores). Key metrics
    are extracted automatically, category proportions may be given as
    ``category_<name>`` columns or a ``categories`` column (``A:0.5|B:0.5``).
    Missing numeric values fall back to the model defaults.
    """
    csv_path = Path(path) if path else CSV_TEMPLATE_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    frame.columns = [_clean_column(c) for c in frame.columns]

    projects: List[Project] = []
    for line_no, record in enumerate(frame.to_dict(orient="records"), start=2):
        try:
            project = _row_to_project(record)
        except ValueError as exc:
            raise ValueError(f"CSV line {line_no}: {exc}") from exc
        if project is not None:
            projects.append(project)

    if not projects:
        raise ValueError(f"No valid project rows found in {csv_path}.")
    return projects
