"""Bulk import of projects from CSV, using src/data/template.csv as the template."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from .paths import TEMPLATE_CSV_PATH
from .project_models import RATIO_FIELDS, Project, NUMERIC_FIELDS, TEXT_FIELDS

PathLike = Union[str, Path]

# Alternative header names accepted in the CSV (normalised header -> Project field)
HEADER_ALIASES: Dict[str, str] = {
    "region": "area",
    "district_type": "business_circle_type",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "avg_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "customers_per_day": "daily_customers",
    "daily_customer_flow": "daily_customers",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
}

_CATEGORY_HEADER = re.compile(r"^(?:category|cat)_(.+)$")


def _normalize_header(header: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _parse_number(text: str) -> float:
    cleaned = str(text).strip().replace(",", "")
    if cleaned.endswith("%"):
        return float(cleaned[:-1].strip()) / 100.0
    return float(cleaned)


def _parse_ratio(text: str) -> float:
    value = _parse_number(text)
    if 1.0 < value <= 100.0:  # interpret as a percentage, e.g. 30 -> 0.30
        value /= 100.0
    return value


def _parse_categories(raw: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for header, value in raw.items():
        match = _CATEGORY_HEADER.match(header)
        if match and str(value).strip():
            categories[match.group(1)] = _parse_ratio(value)

    text = str(raw.get("categories", "")).strip()
    if text:
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                for key, value in parsed.items():
                    categories[str(key)] = _parse_ratio(str(value))
        except json.JSONDecodeError:
            for part in text.split(";"):
                if ":" in part:
                    key, value = part.split(":", 1)
                    if key.strip():
                        categories[key.strip()] = _parse_ratio(value)
    return categories


def import_projects_from_csv(csv_path: Optional[PathLike] = None) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns ``(projects, messages)``. Rows with errors are skipped and reported in
    ``messages``; warnings are reported but the row is kept.
    """
    path = Path(csv_path) if csv_path is not None else TEMPLATE_CSV_PATH
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False,
        skip_blank_lines=True,
        encoding="utf-8-sig",
    )
    frame.columns = [_normalize_header(c) for c in frame.columns]

    projects: List[Project] = []
    messages: List[str] = []

    for index, row in frame.iterrows():
        line_no = int(index) + 2  # header is line 1
        raw: Dict[str, str] = {}
        for header, value in row.items():
            field_name = HEADER_ALIASES.get(str(header), str(header))
            raw[field_name] = "" if value is None else str(value).strip()

        if not any(raw.values()):
            continue

        kwargs: Dict[str, object] = {}
        try:
            for name in TEXT_FIELDS:
                kwargs[name] = raw.get(name, "")
            for name in NUMERIC_FIELDS:
                text = raw.get(name, "")
                if text == "":
                    kwargs[name] = 0.0
                    continue
                if name in RATIO_FIELDS:
                    kwargs[name] = _parse_ratio(text)
                else:
                    kwargs[name] = _parse_number(text)
            kwargs["categories"] = _parse_categories(raw)
            project = Project(**kwargs)  # type: ignore[arg-type]
        except ValueError as exc:
            messages.append(f"Row {line_no} ERROR: cannot parse value ({exc}); row skipped.")
            continue

        errors, warnings = project.validate()
        for warning in warnings:
            messages.append(f"Row {line_no} WARNING: {warning}")
        if errors:
            for error in errors:
                messages.append(f"Row {line_no} ERROR: {error}; row skipped.")
            continue
        projects.append(project)

    return projects, messages
