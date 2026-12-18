"""Bulk import of projects from CSV files using src/data/template.csv as the template."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Dict, List, Optional

from .project_models import NUMERIC_FIELDS, Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

REQUIRED_COLUMNS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
)

DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence": 1.0,
}


def _normalize(header: str) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _parse_categories(norm: Dict[str, str], row_no: int) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for key, value in norm.items():
        if key.startswith("category_") and len(key) > len("category_"):
            if value == "":
                continue
            try:
                categories[key[len("category_"):]] = float(value)
            except ValueError:
                raise ValueError(f"row {row_no}: '{value}' is not a number for column {key}")
    if categories:
        return categories

    raw = norm.get("categories", "")
    if raw:
        try:
            if raw.startswith("{"):
                parsed = json.loads(raw)
                categories = {str(k): float(v) for k, v in parsed.items()}
            else:
                for part in raw.replace(",", ";").split(";"):
                    if not part.strip():
                        continue
                    name, ratio = part.split(":")
                    categories[name.strip()] = float(ratio)
        except (ValueError, TypeError, json.JSONDecodeError):
            raise ValueError(f"row {row_no}: invalid categories value '{raw}'")
        if categories:
            return categories

    return {"general": 1.0}


def _row_to_project(norm: Dict[str, str], row_no: int) -> Project:
    kwargs: Dict[str, object] = {
        "name": norm.get("name") or f"project_row_{row_no}",
        "city": norm.get("city", ""),
        "area": norm.get("area", norm.get("region", "")),
        "business_circle_type": norm.get("business_circle_type", ""),
    }
    for field_name in NUMERIC_FIELDS:
        raw = norm.get(field_name, "")
        if raw == "":
            if field_name in REQUIRED_COLUMNS:
                raise ValueError(f"row {row_no}: missing value for required column {field_name}")
            kwargs[field_name] = DEFAULTS[field_name]
            continue
        try:
            kwargs[field_name] = float(raw)
        except ValueError:
            raise ValueError(f"row {row_no}: '{raw}' is not a number for column {field_name}")
    kwargs["categories"] = _parse_categories(norm, row_no)
    return Project(**kwargs)  # type: ignore[arg-type]


def import_projects_from_csv(path: Optional[Path] = None) -> List[Project]:
    """Import projects from a CSV file. Key metrics are extracted from matching columns."""
    csv_path = Path(path) if path is not None else TEMPLATE_PATH
    with open(csv_path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError("The CSV file has no header row.")
        headers = {_normalize(h) for h in reader.fieldnames if h is not None}
        missing = [c for c in REQUIRED_COLUMNS if c not in headers]
        if missing:
            raise ValueError(f"The CSV file is missing required columns: {', '.join(missing)}")

        projects: List[Project] = []
        for row_no, row in enumerate(reader, start=2):
            norm = {
                _normalize(k): (v or "").strip()
                for k, v in row.items()
                if k is not None
            }
            if not any(norm.values()):
                continue
            projects.append(_row_to_project(norm, row_no))
    return projects
