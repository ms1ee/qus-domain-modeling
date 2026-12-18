"""Bulk import of projects from CSV files (template: src/data/template.csv)."""
from __future__ import annotations

import json
import re
from dataclasses import MISSING, fields
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

import pandas as pd

from ..core.paths import TEMPLATE_PATH
from ..core.project_models import NUMERIC_FIELDS, TEXT_FIELDS, Project

COLUMN_ALIASES = {
    "store_name": "name",
    "store": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "price": "avg_item_price",
    "average_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_flow": "daily_customers",
    "conversion": "conversion_rate",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
}
CATEGORY_PREFIXES = ("category_", "cat_")


def _canonical_header(header: Any) -> str:
    normalized = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "_", str(header).strip().lower()).strip("_")
    return COLUMN_ALIASES.get(normalized, normalized)


def parse_number(raw: Any, label: str) -> float:
    """Parse a numeric cell; supports thousands separators and trailing percent signs."""
    text = str(raw).strip().replace(",", "")
    if text == "":
        raise ValueError(f"'{label}' is empty")
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"'{label}' is not a number: {raw!r}") from exc
    return value / 100.0 if is_percent else value


def _normalize_category_scale(categories: Dict[str, float]) -> Dict[str, float]:
    total = sum(categories.values())
    if total > 1.5:  # values given as percentages
        return {key: value / 100.0 for key, value in categories.items()}
    return categories


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse ``name:ratio`` pairs (comma separated) or a JSON object into a dict."""
    text = text.strip()
    if not text:
        return {}
    if text.startswith("{"):
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid category JSON: {exc}") from exc
        categories = {str(k).strip(): float(v) for k, v in raw.items()}
    else:
        categories = {}
        for part in re.split(r"[,;]", text):
            part = part.strip()
            if not part:
                continue
            if ":" not in part:
                raise ValueError(f"Category entry must be name:ratio, got '{part}'")
            name, ratio = part.split(":", 1)
            name = name.strip()
            if not name:
                raise ValueError(f"Category name missing in '{part}'")
            try:
                categories[name] = float(ratio.strip().rstrip("%"))
            except ValueError as exc:
                raise ValueError(f"Category ratio is not a number in '{part}'") from exc
    return _normalize_category_scale(categories)


def format_category_text(categories: Dict[str, float]) -> str:
    """Inverse of :func:`parse_category_text` for prompts."""
    return ",".join(f"{name}:{ratio:g}" for name, ratio in categories.items())


def _required_fields() -> List[str]:
    return [
        f.name
        for f in fields(Project)
        if f.default is MISSING and f.default_factory is MISSING  # type: ignore[misc]
    ]


def _row_to_project(row: Dict[str, Any], row_no: int) -> Project:
    kwargs: Dict[str, Any] = {}
    for name in TEXT_FIELDS:
        value = str(row.get(name, "")).strip()
        if value:
            kwargs[name] = value
    for name in NUMERIC_FIELDS:
        raw = row.get(name, "")
        if str(raw).strip() == "":
            continue
        kwargs[name] = parse_number(raw, name)

    categories: Dict[str, float] = {}
    categories_text = str(row.get("categories", "")).strip()
    if categories_text:
        categories.update(parse_category_text(categories_text))
    for column, value in row.items():
        for prefix in CATEGORY_PREFIXES:
            if column.startswith(prefix) and str(value).strip():
                categories[column[len(prefix):]] = parse_number(value, column)
                break
    if categories:
        kwargs["categories"] = _normalize_category_scale(categories)

    if not kwargs.get("name"):
        kwargs["name"] = f"imported_store_{row_no - 1}"
    missing = [name for name in _required_fields() if name not in kwargs]
    if missing:
        raise ValueError("missing required fields: " + ", ".join(missing))
    return Project(**kwargs)


def import_projects_from_csv(path: Union[str, Path] = TEMPLATE_PATH) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns ``(projects, messages)``; rows that cannot be converted are skipped
    and described in ``messages``.
    """
    csv_path = Path(path)
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_canonical_header(column) for column in frame.columns]

    projects: List[Project] = []
    messages: List[str] = []
    for row_no, row in enumerate(frame.to_dict(orient="records"), start=2):
        try:
            projects.append(_row_to_project(row, row_no))
        except ValueError as exc:
            messages.append(f"Row {row_no} skipped: {exc}")
    messages.insert(0, f"Imported {len(projects)} of {len(frame)} data rows from {csv_path.name}.")
    return projects, messages
