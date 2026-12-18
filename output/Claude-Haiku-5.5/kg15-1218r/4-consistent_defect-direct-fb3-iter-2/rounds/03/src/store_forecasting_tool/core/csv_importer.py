"""Bulk import of projects from CSV, using src/data/template.csv as the import template.

Column rules:
- Column names match Project field names (case-insensitive).
- Category ratios are given either as columns named category_<name> (or cat_<name>),
  or as one JSON-object column named "categories".
- Optional fields fall back to Project defaults when the column is missing or empty.
"""

from __future__ import annotations

import json
from dataclasses import MISSING, fields
from pathlib import Path
from typing import Dict, List, Tuple, Union

import pandas as pd

from .project_models import DATA_DIR, Project

TEMPLATE_PATH = DATA_DIR / "template.csv"
_CATEGORY_PREFIXES = ("category_", "cat_")


def _parse_categories(values: Dict[str, str], lookup: Dict[str, str]) -> Dict[str, str]:
    if "categories" in lookup and values[lookup["categories"]]:
        raw = values[lookup["categories"]]
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            raise ValueError("categories column must contain a JSON object") from None
        if not isinstance(parsed, dict):
            raise ValueError("categories column must contain a JSON object")
        return parsed
    categories: Dict[str, str] = {}
    for lower, original in lookup.items():
        for prefix in _CATEGORY_PREFIXES:
            if lower.startswith(prefix) and values[original] != "":
                categories[original[len(prefix):]] = values[original]
                break
    if not categories:
        raise ValueError("no category columns found (expected category_<name> columns)")
    return categories


def row_to_project(values: Dict[str, str]) -> Project:
    """Convert one CSV row (already stripped to strings) into a Project."""
    lookup = {key.lower(): key for key in values}
    data: Dict[str, object] = {}
    for field in fields(Project):
        if field.name == "categories":
            continue
        column = lookup.get(field.name)
        if column is not None and values[column] != "":
            data[field.name] = values[column]
    missing = [
        f.name for f in fields(Project)
        if f.name != "categories"
        and f.default is MISSING
        and f.default_factory is MISSING
        and f.name not in data
    ]
    if missing:
        raise ValueError(f"missing required values: {', '.join(missing)}")
    data["categories"] = _parse_categories(values, lookup)
    return Project(**data)


def import_projects_from_csv(path: Union[str, Path] = TEMPLATE_PATH) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns (projects, errors); errors contain one message per rejected row.
    """
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [str(c).strip() for c in frame.columns]
    projects: List[Project] = []
    errors: List[str] = []
    for position, (_, row) in enumerate(frame.iterrows(), start=2):
        values = {str(k).strip(): str(v).strip() for k, v in row.items()}
        if not any(values.values()):
            continue
        try:
            projects.append(row_to_project(values))
        except (ValueError, TypeError) as exc:
            errors.append(f"line {position}: {exc}")
    return projects, errors
