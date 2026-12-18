"""Bulk CSV import of project parameters.

The template file src/data/template.csv is the reference for column names.
Column headers are normalized (lower case, underscores), so common aliases
are accepted. Category shares may be given as separate columns named
"category_<name>" (optionally suffixed with _ratio/_share) or as a single
"categories" column such as "Rice:60;Noodles:40".
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_io import TEMPLATE_PATH
from .project_models import NUMERIC_FIELDS, RATIO_FIELDS, TEXT_FIELDS, Project

__all__ = ["TEMPLATE_PATH", "import_projects_from_csv", "parse_categories_text", "normalize_header"]

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "circle_type",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_traffic", "daily_visitors", "exposure"),
    "conversion_rate": ("conversion_rate", "order_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor", "salary"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "marketing"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

REQUIRED_FIELDS: tuple[str, ...] = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
)

CATEGORY_PREFIX = "category_"
CATEGORY_SUFFIXES: tuple[str, ...] = ("_ratio", "_share", "_proportion", "_pct", "_percent")


def normalize_header(header: Any) -> str:
    """Normalize a CSV header to lower-case snake case."""
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _build_alias_lookup() -> dict[str, str]:
    lookup: dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            lookup[normalize_header(alias)] = field_name
    return lookup


ALIAS_LOOKUP: dict[str, str] = _build_alias_lookup()


def _category_name_from_header(normalized: str) -> str:
    name = normalized[len(CATEGORY_PREFIX):]
    for suffix in CATEGORY_SUFFIXES:
        if name.endswith(suffix) and len(name) > len(suffix):
            name = name[: -len(suffix)]
            break
    return name.strip("_")


def _parse_number(raw: Any, field_name: str, row_no: int) -> float | None:
    """Parse a numeric cell. Returns None for empty cells.

    Percent signs are divided by 100. Ratio fields given as values above 1
    (e.g. 35 for 35%) are also converted to proportions.
    """
    text = str(raw).strip()
    if text == "":
        return None
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    text = text.replace(",", "")
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(
            f"Row {row_no}: '{raw}' is not a valid number for '{field_name}'."
        ) from exc
    if is_percent:
        return value / 100.0
    if field_name in RATIO_FIELDS and value > 1.0:
        return value / 100.0
    return value


def parse_categories_text(text: str, row_no: int = 0) -> dict[str, float]:
    """Parse 'Name:share;Name:share' text into a dictionary."""
    result: dict[str, float] = {}
    for chunk in re.split(r"[;|]", text):
        chunk = chunk.strip()
        if not chunk:
            continue
        if ":" in chunk:
            name, raw = chunk.split(":", 1)
        elif "=" in chunk:
            name, raw = chunk.split("=", 1)
        else:
            raise ValueError(f"Row {row_no}: category entry '{chunk}' must look like 'name:share'.")
        name = name.strip()
        value = _parse_number(raw, name, row_no)
        if not name or value is None:
            raise ValueError(f"Row {row_no}: invalid category entry '{chunk}'.")
        result[name] = value
    return result


def _normalize_categories(categories: dict[str, float]) -> dict[str, float]:
    if not categories:
        return {}
    total = sum(categories.values())
    if total > 1.5:
        return {name: value / 100.0 for name, value in categories.items()}
    return categories


def import_projects_from_csv(csv_path: Path | str) -> list[Project]:
    """Import projects from a CSV file and extract the key metrics."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    columns = list(frame.columns)
    normalized = {column: normalize_header(column) for column in columns}

    field_columns: dict[str, str] = {}
    category_columns: list[tuple[str, str]] = []
    categories_column: str | None = None

    for column in columns:
        norm = normalized[column]
        if norm in ("categories", "category"):
            if categories_column is None:
                categories_column = column
        elif norm.startswith(CATEGORY_PREFIX):
            cat_name = _category_name_from_header(norm)
            if cat_name:
                category_columns.append((column, cat_name))
        elif norm in ALIAS_LOOKUP:
            field_columns.setdefault(ALIAS_LOOKUP[norm], column)

    missing = [field_name for field_name in REQUIRED_FIELDS if field_name not in field_columns]
    if missing:
        raise ValueError("CSV is missing required columns: " + ", ".join(missing))

    projects: list[Project] = []
    for index, row in frame.iterrows():
        row_no = int(index) + 2  # header is line 1
        if all(str(value).strip() == "" for value in row.tolist()):
            continue

        values: dict[str, Any] = {}
        for field_name in TEXT_FIELDS:
            column = field_columns.get(field_name)
            values[field_name] = str(row[column]).strip() if column else ""

        for field_name in NUMERIC_FIELDS:
            column = field_columns.get(field_name)
            parsed = _parse_number(row[column], field_name, row_no) if column else None
            if parsed is None:
                if field_name in REQUIRED_FIELDS:
                    raise ValueError(f"Row {row_no}: required value '{field_name}' is missing.")
                parsed = 0.0
            values[field_name] = parsed

        categories: dict[str, float] = {}
        for column, cat_name in category_columns:
            parsed = _parse_number(row[column], cat_name, row_no)
            if parsed is not None:
                categories[cat_name] = parsed
        if categories_column is not None:
            text = str(row[categories_column]).strip()
            if text:
                categories.update(parse_categories_text(text, row_no))
        values["categories"] = _normalize_categories(categories)

        if not values["name"]:
            values["name"] = f"store_{row_no}"

        projects.append(Project(**values))
    return projects
