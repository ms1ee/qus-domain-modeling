"""Bulk import of projects from CSV, using src/data/template.csv as the column reference."""
from __future__ import annotations

import json
from dataclasses import MISSING, fields
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from ..config import TEMPLATE_PATH
from .project_models import CostTier, NUMERIC_FIELDS, Project

REQUIRED_COLUMNS = ("name", "avg_item_price", "daily_customers", "conversion_rate")
EXCLUDED_FIELDS = {"id", "file_path", "created_at"}
SPECIAL_COLUMNS = {"categories", "ingredient_cost_tiers", "platform_fee_tiers"}
PROJECT_FIELD_NAMES = {f.name for f in fields(Project)}


def _normalise_header(column: Any) -> str:
    return str(column).strip().lower().replace(" ", "_").replace("-", "_")


def _parse_number(text: Any) -> Optional[float]:
    """Parse a numeric cell; supports percentages such as '5%'. Empty cells return None."""
    value = str(text).strip()
    if value == "" or value.lower() == "nan":
        return None
    if value.endswith("%"):
        return float(value[:-1].strip()) / 100.0
    return float(value)


def _parse_pairs(text: Any) -> list[tuple[str, float]]:
    """Parse 'key:value;key:value' or a JSON object into (key, float) pairs."""
    value = str(text).strip()
    if value == "" or value.lower() == "nan":
        return []
    if value.startswith("{"):
        data = json.loads(value)
        return [(str(k), float(v)) for k, v in data.items()]
    pairs: list[tuple[str, float]] = []
    for part in value.split(";"):
        part = part.strip()
        if not part:
            continue
        key, _, raw = part.partition(":")
        number = _parse_number(raw)
        pairs.append((key.strip(), 0.0 if number is None else number))
    return pairs


def _parse_tiers(row: pd.Series, columns, column: str) -> list[CostTier]:
    if column not in columns:
        return []
    return [CostTier(threshold=float(k), discount_rate=v) for k, v in _parse_pairs(row[column])]


def _parse_categories(row: pd.Series, columns) -> dict[str, float]:
    if "categories" in columns and str(row["categories"]).strip():
        return dict(_parse_pairs(row["categories"]))
    result: dict[str, float] = {}
    for col in columns:
        if col.startswith("category_"):
            value = _parse_number(row[col])
            if value is not None:
                result[col[len("category_"):].replace("_", " ")] = value
    return result


def _row_to_project(row: pd.Series, columns) -> Project:
    values: dict[str, Any] = {}
    for col in columns:
        if col in EXCLUDED_FIELDS or col in SPECIAL_COLUMNS or col not in PROJECT_FIELD_NAMES:
            continue
        raw = str(row[col]).strip()
        if raw == "":
            continue
        values[col] = _parse_number(raw) if col in NUMERIC_FIELDS else raw

    for col in REQUIRED_COLUMNS:
        if col not in values:
            raise ValueError(f"missing value for '{col}'")

    values["categories"] = _parse_categories(row, columns)
    values["ingredient_cost_tiers"] = _parse_tiers(row, columns, "ingredient_cost_tiers")
    values["platform_fee_tiers"] = _parse_tiers(row, columns, "platform_fee_tiers")

    # Fill missing required fields with neutral defaults; fields with dataclass defaults keep them.
    for f in fields(Project):
        if f.name in values or f.name in EXCLUDED_FIELDS:
            continue
        if f.default is not MISSING or f.default_factory is not MISSING:
            continue
        values[f.name] = 0.0 if f.name in NUMERIC_FIELDS else ""
    return Project(**values)


def import_projects_from_csv(file_path: Optional[str | Path] = None) -> list[Project]:
    """Import projects from a CSV file. Key metrics are extracted automatically."""
    path = Path(file_path) if file_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame.columns = [_normalise_header(c) for c in frame.columns]

    missing = [c for c in REQUIRED_COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    projects: list[Project] = []
    columns = list(frame.columns)
    for line_no, (_, row) in enumerate(frame.iterrows(), start=2):
        if not str(row.get("name", "")).strip():
            continue
        try:
            projects.append(_row_to_project(row, columns))
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"CSV line {line_no}: {exc}") from exc
    if not projects:
        raise ValueError("No valid data rows were found in the CSV file.")
    return projects


def extract_key_metrics(projects: list[Project]) -> pd.DataFrame:
    """Summarise the key metrics of imported projects as a DataFrame."""
    rows = []
    for p in projects:
        rows.append({
            "name": p.name,
            "city": p.city,
            "area": p.area,
            "business_circle_type": p.business_circle_type,
            "avg_item_price": p.avg_item_price,
            "daily_customers": p.daily_customers,
            "conversion_rate": p.conversion_rate,
            "monthly_rent": p.monthly_rent,
            "monthly_labor_cost": p.monthly_labor_cost,
            "initial_investment": p.initial_investment,
        })
    return pd.DataFrame(rows)
