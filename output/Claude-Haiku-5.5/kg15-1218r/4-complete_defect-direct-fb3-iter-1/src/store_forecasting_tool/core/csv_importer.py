"""Bulk import of projects from CSV, using src/data/template.csv as the template.

Column headers are matched case-insensitively and with spaces/hyphens replaced
by underscores, so they correspond to the Project field names. Categories can be
given either as a JSON object / "name:ratio;name:ratio" string in a ``categories``
column, or as one column per category named ``category_<name>`` (value = ratio).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Dict, List, Tuple, Union

from .project_models import NUMERIC_FIELDS, TEXT_FIELDS, Project
from .project_io import TEMPLATE_PATH


def _normalise_header(header: str) -> str:
    return header.strip().lower().replace(" ", "_").replace("-", "_")


def _parse_category_text(raw: str) -> Dict[str, float]:
    raw = raw.strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return {str(k).strip(): float(v) for k, v in data.items()}
    except (ValueError, TypeError):
        pass
    categories: Dict[str, float] = {}
    for part in raw.split(";"):
        if not part.strip():
            continue
        name, _, value = part.partition(":")
        categories[name.strip()] = float(value)
    return categories


def _extract_categories(row: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    if "categories" in row:
        categories.update(_parse_category_text(row["categories"]))
    for key, value in row.items():
        if not (key.startswith("category_") or key.startswith("cat_")):
            continue
        if value is None or str(value).strip() == "":
            continue
        name = key.split("_", 1)[1]
        if name.endswith("_ratio"):
            name = name[: -len("_ratio")]
        categories[name.replace("_", " ").strip()] = float(value)
    return categories


def _row_to_project(row: Dict[str, str], line_no: int) -> Project:
    data: Dict[str, object] = {}
    for attr in TEXT_FIELDS:
        data[attr] = (row.get(attr) or "").strip()
    if not data["name"]:
        raise ValueError(f"line {line_no}: project name is empty")
    for attr in NUMERIC_FIELDS:
        raw = (row.get(attr) or "").strip()
        if raw == "":
            raise ValueError(f"line {line_no}: missing value for '{attr}'")
        try:
            data[attr] = float(raw)
        except ValueError as exc:
            raise ValueError(f"line {line_no}: '{attr}' is not a number ({raw})") from exc
    data["categories"] = _extract_categories(row)
    if not data["categories"]:
        raise ValueError(f"line {line_no}: no category information found")
    return Project(**data)


def import_projects_from_csv(
    path: Union[str, Path, None] = None,
) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns (projects, errors). Rows that fail validation are skipped and their
    error messages are returned in errors.
    """
    csv_path = Path(path) if path else TEMPLATE_PATH
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    projects: List[Project] = []
    errors: List[str] = []
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for line_no, raw_row in enumerate(reader, start=2):
            row = {
                _normalise_header(key): (value if value is not None else "")
                for key, value in raw_row.items()
                if key is not None
            }
            try:
                projects.append(_row_to_project(row, line_no))
            except (ValueError, TypeError) as exc:
                errors.append(str(exc))
    return projects, errors
