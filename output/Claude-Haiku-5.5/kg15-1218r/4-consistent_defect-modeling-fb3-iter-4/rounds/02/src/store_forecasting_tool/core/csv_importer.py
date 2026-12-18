"""Bulk import of store projects from CSV files.

The import template is ``src/data/template.csv``. Column names follow the
project field names (``name``, ``city``, ``area``, ``business_circle_type``,
``longitude``, ``latitude``, ``avg_item_price``, ``daily_customers``,
``conversion_rate``, ``ingredient_cost_ratio``, ``packaging_cost_ratio``,
``monthly_rent``, ``monthly_labor_cost``, ``monthly_marketing_cost``,
``commission_rate``, ``platform_fee_rate``, ``initial_investment``).

Category proportions can be given either in one ``categories`` column such as
``drink:0.3;staple:0.5;snack:0.2`` or in one ``category_<name>`` column per
category. Ratios may be written as fractions (0.3) or percentages (30%).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Union

import pandas as pd

from .project_models import NUMERIC_FIELDS, TEXT_FIELDS, Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

CATEGORY_COLUMN = "categories"
CATEGORY_COLUMN_PREFIX = "category_"


def _parse_number(text: object, column: str, line: Optional[int] = None) -> float:
    raw = str(text).strip().replace(",", "")
    where = f"line {line}: " if line is not None else ""
    if not raw:
        raise ValueError(f"{where}column '{column}' is empty")
    percent = raw.endswith("%")
    if percent:
        raw = raw[:-1].strip()
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{where}column '{column}' has non-numeric value '{text}'") from None
    return value / 100.0 if percent else value


def parse_categories(text: object) -> Dict[str, float]:
    """Parse ``name:ratio;name:ratio`` (separators ``;``, ``|``) into a dictionary."""
    result: Dict[str, float] = {}
    content = str(text or "").strip()
    if not content:
        return result
    for chunk in re.split(r"[;|]", content):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = re.split(r"[:=]", chunk, maxsplit=1)
        if len(parts) != 2 or not parts[0].strip():
            raise ValueError(f"invalid category item '{chunk}', expected name:ratio")
        result[parts[0].strip()] = _parse_number(parts[1], "categories")
    return result


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Read projects from a CSV file (defaults to the bundled template)."""
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    frame.columns = [str(column).strip() for column in frame.columns]

    projects: List[Project] = []
    for index, row in frame.iterrows():
        values = {str(key).strip(): str(value).strip() for key, value in row.items()}
        if not any(values.values()):
            continue
        line = int(index) + 2
        data: Dict[str, object] = {}
        for field_name in TEXT_FIELDS:
            data[field_name] = values.get(field_name, "")
        for field_name in NUMERIC_FIELDS:
            data[field_name] = _parse_number(values.get(field_name, ""), field_name, line)

        categories = parse_categories(values.get(CATEGORY_COLUMN, ""))
        for column, value in values.items():
            if column.startswith(CATEGORY_COLUMN_PREFIX) and value:
                category_name = column[len(CATEGORY_COLUMN_PREFIX):]
                categories[category_name] = _parse_number(value, column, line)
        data["categories"] = categories

        if not str(data["name"]):
            raise ValueError(f"line {line}: store name is empty")
        projects.append(Project(**data))
    return projects
