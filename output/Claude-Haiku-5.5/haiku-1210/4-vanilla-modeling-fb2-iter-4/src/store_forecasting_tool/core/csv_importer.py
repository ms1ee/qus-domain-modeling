"""Bulk project import from CSV. The template is src/data/template.csv.

Columns are matched by project field names (case-insensitive, spaces/hyphens
become underscores). Common aliases such as ``region`` for ``area`` are accepted.
The ``categories`` column uses the form ``Rice bowls:0.5;Drinks:0.2;Snacks:0.3``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

import pandas as pd

from .paths import TEMPLATE_CSV_PATH
from .project_models import CORE_FIELDS, NUMERIC_FIELDS, Project, parse_categories_text

COLUMN_ALIASES = {
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "price": "avg_item_price",
}


@dataclass
class CSVImportRecord:
    file_path: str
    template_path: str
    imported_at: datetime
    record_count: int
    errors: List[str] = field(default_factory=list)


def normalize_column_name(name: Any) -> str:
    key = str(name).strip().lower().replace(" ", "_").replace("-", "_")
    return COLUMN_ALIASES.get(key, key)


def _row_to_project(values: Dict[str, str]) -> Project:
    kwargs: Dict[str, Any] = {}
    for field_name in CORE_FIELDS:
        raw = values[field_name]
        if field_name in NUMERIC_FIELDS:
            if raw == "":
                raise ValueError(f"'{field_name}' is empty")
            kwargs[field_name] = float(raw.replace(",", ""))
        elif field_name == "categories":
            kwargs[field_name] = parse_categories_text(raw) if raw else {}
        else:
            kwargs[field_name] = raw
    if not kwargs["name"]:
        raise ValueError("'name' is empty")
    if not kwargs["categories"]:
        raise ValueError("'categories' is empty")
    return Project(**kwargs)


def extract_key_metrics(project: Project) -> Dict[str, Any]:
    """Key metrics pulled out of an imported project for quick review."""
    return {
        "name": project.name,
        "city": project.city,
        "area": project.area,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "monthly_fixed_cost": project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
    }


def import_projects_from_csv(
    file_path: Union[str, Path],
    template_path: Union[str, Path] = TEMPLATE_CSV_PATH,
) -> Tuple[List[Project], CSVImportRecord]:
    """Read projects from a CSV file. Returns (projects, import record).

    Rows that cannot be converted are skipped and described in ``record.errors``.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    df = pd.read_csv(path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    df.columns = [normalize_column_name(c) for c in df.columns]
    missing = [c for c in CORE_FIELDS if c not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    projects: List[Project] = []
    errors: List[str] = []
    for idx, row in df.iterrows():
        row_number = int(idx) + 2  # header is line 1
        values = {c: str(row[c]).strip() for c in CORE_FIELDS}
        if all(v == "" for v in values.values()):
            continue
        try:
            projects.append(_row_to_project(values))
        except (ValueError, TypeError) as exc:
            errors.append(f"Row {row_number}: {exc}")

    record = CSVImportRecord(
        file_path=str(path),
        template_path=str(template_path),
        imported_at=datetime.now(),
        record_count=len(projects),
        errors=errors,
    )
    return projects, record
