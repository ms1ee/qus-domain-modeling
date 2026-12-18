"""Bulk CSV import of store projects using src/data/template.csv as the template.

Column headers are matched (case-insensitively, with spaces/hyphens turned into
underscores) to the Project field names. Categories can be supplied either as a
single 'categories' column (e.g. 'staple:0.5;snack:0.3;beverage:0.2') or as
one 'category_<name>' column per category.
"""

from __future__ import annotations

import csv
import json
from dataclasses import MISSING, fields
from pathlib import Path
from typing import Any

from .project_models import FIELD_RANGES, Project, parse_category_text


def _normalise_header(header: str) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _parse_number(raw: Any, label: str, row_no: int) -> float:
    text = str(raw).strip().replace(",", "")
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1]
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"Row {row_no}: '{label}' value '{raw}' is not a number.") from exc
    return value / 100.0 if is_percent else value


def _parse_categories(row: dict[str, str], row_no: int) -> dict[str, float]:
    result: dict[str, float] = {}
    raw = row.get("categories", "")
    if raw:
        if raw.startswith("{"):
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Row {row_no}: invalid JSON in 'categories'.") from exc
            result.update({str(k): float(v) for k, v in parsed.items()})
        else:
            result.update(parse_category_text(raw))
    prefix = "category_"
    for key, value in row.items():
        if key.startswith(prefix) and value:
            result[key[len(prefix):]] = _parse_number(value, key, row_no)
    return result


def _row_to_project(row: dict[str, str], row_no: int) -> Project:
    kwargs: dict[str, Any] = {}
    for spec in fields(Project):
        name = spec.name
        if name == "categories":
            kwargs[name] = _parse_categories(row, row_no)
            continue
        raw = row.get(name, "")
        if raw == "":
            if spec.default is MISSING and spec.default_factory is MISSING:
                raise ValueError(f"Row {row_no}: missing required column '{name}'.")
            continue
        if name in FIELD_RANGES:
            kwargs[name] = _parse_number(raw, name, row_no)
        else:
            kwargs[name] = raw
    return Project(**kwargs)


def import_projects_from_csv(path: Path | str) -> list[Project]:
    """Import every non-empty row of a CSV file as a Project."""
    path = Path(path)
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV file {path} has no header row.")
        reader.fieldnames = [_normalise_header(h) for h in reader.fieldnames]
        projects: list[Project] = []
        for row_no, raw_row in enumerate(reader, start=2):
            row = {
                key: (value.strip() if isinstance(value, str) else "")
                for key, value in raw_row.items()
                if key is not None
            }
            if not any(row.values()):
                continue
            projects.append(_row_to_project(row, row_no))
    return projects


def extract_key_metrics(projects: list[Project]) -> dict[str, float]:
    """Extract summary metrics automatically from imported projects."""
    count = len(projects)
    if count == 0:
        return {"project_count": 0.0}
    return {
        "project_count": float(count),
        "avg_item_price_mean": sum(p.avg_item_price for p in projects) / count,
        "daily_customers_total": sum(p.daily_customers for p in projects),
        "conversion_rate_mean": sum(p.conversion_rate for p in projects) / count,
        "monthly_rent_mean": sum(p.monthly_rent for p in projects) / count,
        "monthly_labor_cost_mean": sum(p.monthly_labor_cost for p in projects) / count,
        "initial_investment_total": sum(p.initial_investment for p in projects),
    }
