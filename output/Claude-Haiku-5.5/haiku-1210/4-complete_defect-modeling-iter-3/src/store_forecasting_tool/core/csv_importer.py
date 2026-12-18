"""Bulk import of store parameters from CSV, using src/data/template.csv as template.

Column rules:
- Text columns: name, city, area, business_circle_type
- Numeric columns: longitude, latitude, avg_item_price, daily_customers,
  conversion_rate, ingredient_cost_ratio, packaging_cost_ratio, monthly_rent,
  monthly_labor_cost, monthly_marketing_cost, commission_rate,
  platform_fee_rate, initial_investment
- Category columns: any column starting with ``category_``; the suffix is the
  category name and the cell value is its proportion (blank cells are skipped).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import List, Optional, Union

import pandas as pd

from .config import TEMPLATE_PATH
from .project_models import CONSTRUCTOR_NUMERIC_FIELDS, TEXT_FIELDS, Project

CATEGORY_PREFIX = "category_"

PathLike = Union[str, Path]


def read_template_columns(template_path: Optional[PathLike] = None) -> List[str]:
    """Return the column names defined by the import template."""
    path = Path(template_path) if template_path else TEMPLATE_PATH
    frame = pd.read_csv(path, nrows=0, encoding="utf-8-sig")
    return [str(column).strip() for column in frame.columns]


def _parse_number(raw: str, field_name: str) -> float:
    text = raw.strip()
    if text == "":
        raise ValueError(f"'{field_name}' is empty")
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"'{field_name}' value '{text}' is not a number") from None
    if math.isnan(value):
        raise ValueError(f"'{field_name}' value is NaN")
    return value


def import_projects_from_csv(csv_path: Optional[PathLike] = None) -> List[Project]:
    """Import one project per non-empty CSV row.

    Raises FileNotFoundError if the file does not exist and ValueError for
    missing columns or malformed rows.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [str(column).strip() for column in frame.columns]

    required = list(TEXT_FIELDS) + list(CONSTRUCTOR_NUMERIC_FIELDS)
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise ValueError("CSV is missing required columns: " + ", ".join(missing))

    category_columns = [c for c in frame.columns if c.startswith(CATEGORY_PREFIX)]

    projects: List[Project] = []
    for index, row in frame.iterrows():
        line_number = int(index) + 2  # header is line 1
        if not any(str(row[column]).strip() for column in frame.columns):
            continue
        try:
            kwargs = {field: str(row[field]).strip() for field in TEXT_FIELDS}
            for field in CONSTRUCTOR_NUMERIC_FIELDS:
                kwargs[field] = _parse_number(str(row[field]), field)
            categories = {}
            for column in category_columns:
                raw = str(row[column]).strip()
                if raw:
                    categories[column[len(CATEGORY_PREFIX):]] = _parse_number(raw, column)
            kwargs["categories"] = categories
            projects.append(Project(**kwargs))
        except ValueError as exc:
            raise ValueError(f"Row {line_number}: {exc}") from exc
    return projects
