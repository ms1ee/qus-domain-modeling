"""Bulk CSV import of projects using src/data/template.csv as the template."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd

from .project_models import NUMERIC_FIELDS, TEMPLATE_CSV_PATH, TEXT_FIELDS, Project

CATEGORY_PREFIX = "category_"

ALIASES = {
    "name": ("store_name", "store", "shop_name"),
    "city": ("city_name",),
    "area": ("region", "district"),
    "business_circle_type": ("business_district_type", "circle_type", "district_type"),
    "longitude": ("lng", "lon"),
    "latitude": ("lat",),
    "avg_item_price": ("average_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_customer_count", "daily_traffic", "exposure"),
    "conversion_rate": ("in_store_conversion_rate",),
    "ingredient_cost_ratio": ("ingredient_ratio",),
    "packaging_cost_ratio": ("packaging_ratio",),
    "monthly_rent": ("rent",),
    "monthly_labor_cost": ("labor_cost", "labor"),
    "monthly_marketing_cost": ("marketing_cost", "marketing"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee",),
    "initial_investment": ("investment",),
}


def _normalise_header(header: object) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _resolve_columns(columns: list) -> tuple[dict[str, str], dict[str, str]]:
    """Map canonical field names to original CSV headers.

    Returns (field_to_header, category_name_to_header).
    """
    normalised = {_normalise_header(c): c for c in columns}
    mapping: dict[str, str] = {}
    required = TEXT_FIELDS + NUMERIC_FIELDS
    for field in required:
        for candidate in (field,) + ALIASES.get(field, ()):
            if candidate in normalised:
                mapping[field] = normalised[candidate]
                break
    missing = [f for f in required if f not in mapping]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")
    category_cols = {
        key[len(CATEGORY_PREFIX):]: original
        for key, original in normalised.items()
        if key.startswith(CATEGORY_PREFIX) and len(key) > len(CATEGORY_PREFIX)
    }
    return mapping, category_cols


def _to_float(raw: object, label: str, row_no: int) -> float:
    text = str(raw).strip()
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"Row {row_no}: '{label}' is not a number ({raw!r})") from exc
    return value / 100.0 if is_percent else value


def import_projects_from_csv(path: Optional[Path] = None) -> list[Project]:
    """Import projects from a CSV file (defaults to src/data/template.csv).

    Column names are matched case-insensitively against the Project field names
    and common aliases. Category columns are named ``category_<name>``.
    """
    csv_path = Path(path) if path else TEMPLATE_CSV_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    mapping, category_cols = _resolve_columns(list(frame.columns))

    projects: list[Project] = []
    for idx, row in frame.iterrows():
        row_no = int(idx) + 2  # header is line 1
        name = str(row[mapping["name"]]).strip()
        if not name:
            continue

        values: dict = {}
        for field in TEXT_FIELDS:
            values[field] = str(row[mapping[field]]).strip()
        for field in NUMERIC_FIELDS:
            values[field] = _to_float(row[mapping[field]], field, row_no)

        categories: dict[str, float] = {}
        for cat_name, header in category_cols.items():
            raw = str(row[header]).strip()
            if raw == "":
                continue
            categories[cat_name] = _to_float(raw, f"category_{cat_name}", row_no)
        if not categories:
            raise ValueError(f"Row {row_no}: no category proportions provided")
        values["categories"] = categories

        projects.append(Project(**values))
    return projects
