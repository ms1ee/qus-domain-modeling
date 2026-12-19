"""Bulk CSV import of projects. The template is src/data/template.csv.

Columns are matched to Project fields by normalised header name (case, spaces,
underscores and hyphens are ignored). Categories may be given as:
  * a 'categories' column with values like "Main:0.5;Sides:0.3;Drinks:0.2"
    or a JSON object, or
  * one column per category named "category_<name>" holding the ratio.
"""
from __future__ import annotations

import csv
import json
import re
from dataclasses import fields
from pathlib import Path

from .project_models import Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

_RESERVED_CATEGORY_COLUMNS = {"categories", "categoryinfluence"}


def _normalize(header: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(header).strip().lower())


def _parse_categories(row: dict, header_map: dict) -> dict:
    if "categories" in header_map:
        raw = (row.get(header_map["categories"]) or "").strip()
        if raw:
            if raw.startswith("{"):
                return {str(k): float(v) for k, v in json.loads(raw).items()}
            result: dict[str, float] = {}
            for part in re.split(r"[;|]", raw):
                if not part.strip():
                    continue
                key, _, value = part.partition(":")
                result[key.strip()] = float(value)
            return result

    result = {}
    for normalized, original in header_map.items():
        if normalized.startswith("category") and normalized not in _RESERVED_CATEGORY_COLUMNS:
            raw = (row.get(original) or "").strip()
            if raw:
                key = re.sub(r"^category[\s_\-]*", "", original.strip(), flags=re.IGNORECASE)
                result[key or original.strip()] = float(raw)
    return result


def import_projects_from_csv(csv_path: str | Path | None = None) -> list[Project]:
    """Import projects from a CSV file (defaults to the bundled template)."""
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []
        rows = list(reader)

    header_map = {_normalize(h): h for h in headers if h}
    field_names = [f.name for f in fields(Project) if f.name != "categories"]

    projects: list[Project] = []
    for line_no, row in enumerate(rows, start=2):
        if not any((value or "").strip() for value in row.values()):
            continue
        data: dict = {}
        for name in field_names:
            column = header_map.get(_normalize(name))
            if column is None:
                continue
            raw = (row.get(column) or "").strip()
            if raw != "":
                data[name] = raw
        data["categories"] = _parse_categories(row, header_map)
        try:
            projects.append(Project.from_dict(data))
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"CSV row {line_no}: {exc}") from exc
    return projects
