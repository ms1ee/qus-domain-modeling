"""Bulk CSV import of store projects using src/data/template.csv as the template."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

from .project_models import NUMERIC_FIELDS, Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

CATEGORY_PREFIXES = ("category_", "category:")
TEXT_COLUMNS = ("name", "city", "area", "business_circle_type")
RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


def _normalize(column: str) -> str:
    return column.strip().lower().replace(" ", "_").replace("-", "_")


def _column(columns: Dict[str, str], field: str) -> str:
    if field not in columns:
        raise ValueError(f"missing column '{field}'")
    return columns[field]


def _text(row: pd.Series, columns: Dict[str, str], field: str) -> str:
    text = str(row[_column(columns, field)]).strip()
    if not text:
        raise ValueError(f"'{field}' is empty")
    return text


def _number(row: pd.Series, columns: Dict[str, str], field: str) -> float:
    text = str(row[_column(columns, field)]).strip().replace(",", "")
    if not text:
        raise ValueError(f"'{field}' is empty")
    if text.endswith("%"):
        value = float(text[:-1]) / 100.0
    else:
        value = float(text)
    if field in RATE_FIELDS and 1 < value <= 100:
        value /= 100.0
    return value


def import_projects_from_csv(csv_path: Path | str = TEMPLATE_PATH) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Each row becomes one project. Columns named after project fields are
    mapped directly; columns named ``category_<name>`` or ``category:<name>``
    provide category proportions. Percent-style values (e.g. ``35%`` or ``35``)
    are converted to fractions for rate and proportion fields.

    Returns ``(projects, issues)`` where issues describe skipped rows.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False)

    columns: Dict[str, str] = {}
    category_columns: Dict[str, str] = {}
    for raw in frame.columns:
        key = _normalize(str(raw))
        matched = False
        for prefix in CATEGORY_PREFIXES:
            if key.startswith(prefix):
                category_columns[raw] = str(raw).strip()[len(prefix):].strip()
                matched = True
                break
        if not matched:
            columns[key] = raw

    projects: List[Project] = []
    issues: List[str] = []
    for index, row in frame.iterrows():
        line = int(index) + 2
        try:
            kwargs: Dict[str, object] = {}
            for field in TEXT_COLUMNS:
                kwargs[field] = _text(row, columns, field)
            for field in NUMERIC_FIELDS:
                kwargs[field] = _number(row, columns, field)

            categories: Dict[str, float] = {}
            for raw, name in category_columns.items():
                text = str(row[raw]).strip()
                if not text:
                    continue
                value = float(text.rstrip("%"))
                if text.endswith("%") or value > 1:
                    value /= 100.0
                if name:
                    categories[name] = value
            if not categories:
                raise ValueError("no category proportions provided")
            kwargs["categories"] = categories
            projects.append(Project(**kwargs))
        except (ValueError, KeyError) as exc:
            issues.append(f"Row {line}: {exc}")
    return projects, issues
