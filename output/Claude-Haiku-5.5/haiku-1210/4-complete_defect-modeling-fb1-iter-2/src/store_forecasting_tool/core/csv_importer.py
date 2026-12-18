"""Bulk CSV import of store projects using src/data/template.csv as the template.

Column names follow the Project field names. Categories can be provided either as
a ``categories`` column (JSON object or ``name:ratio;name:ratio`` text) or as
separate ``category_<name>`` columns.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

from .project_models import NUMERIC_FIELDS, Project

# core/ -> store_forecasting_tool/ -> src/
TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

FIELD_DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "packaging_cost_ratio": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
}


def _to_float(row: Dict[str, str], field: str) -> float:
    raw = row.get(field, "")
    if raw is None or raw == "":
        if field in FIELD_DEFAULTS:
            return FIELD_DEFAULTS[field]
        raise ValueError(f"missing numeric field '{field}'")
    try:
        return float(str(raw).replace(",", ""))
    except ValueError as exc:
        raise ValueError(f"invalid number for '{field}': {raw}") from exc


def _parse_categories(row: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    raw = row.get("categories", "")
    if raw:
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if isinstance(data, dict):
            categories.update({str(k): float(v) for k, v in data.items()})
        else:
            for part in str(raw).split(";"):
                if ":" in part:
                    cat_name, ratio = part.split(":", 1)
                    categories[cat_name.strip()] = float(ratio)
    for key, value in row.items():
        if key.lower().startswith("category_") and value not in ("", None):
            categories[key[len("category_"):]] = float(value)
    if not categories:
        raise ValueError("no category proportions provided")
    return categories


def _row_to_project(row: Dict[str, str]) -> Project:
    cleaned = {str(k).strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items()}
    name = cleaned.get("name", "")
    if not name:
        raise ValueError("missing project name")
    kwargs: Dict[str, object] = {
        "name": name,
        "city": cleaned.get("city", ""),
        "area": cleaned.get("area", ""),
        "business_circle_type": cleaned.get("business_circle_type", ""),
    }
    for field in NUMERIC_FIELDS:
        kwargs[field] = _to_float(cleaned, field)
    kwargs["categories"] = _parse_categories(cleaned)
    return Project(**kwargs)  # type: ignore[arg-type]


def import_projects_from_csv(csv_path) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns a tuple ``(projects, errors)``; rows that cannot be parsed are
    skipped and described in ``errors``.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    df = pd.read_csv(path, dtype=str, keep_default_na=False, skipinitialspace=True)
    df.columns = [str(c).strip() for c in df.columns]
    projects: List[Project] = []
    errors: List[str] = []
    for row_no, row in enumerate(df.to_dict(orient="records"), start=2):
        try:
            projects.append(_row_to_project(row))
        except (ValueError, KeyError) as exc:
            errors.append(f"Row {row_no}: {exc}")
    return projects, errors
