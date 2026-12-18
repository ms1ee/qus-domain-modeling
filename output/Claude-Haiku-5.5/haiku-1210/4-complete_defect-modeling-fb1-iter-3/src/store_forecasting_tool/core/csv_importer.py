"""Bulk import of store projects from CSV files.

The template file src/data/template.csv defines the column set. Columns are
matched by normalised header name (lower case, non-alphanumerics replaced by
underscores) and by the aliases listed in FIELD_ALIASES. Category proportions
can be given either as ``category_<name>`` columns or as a single
``categories`` column such as ``staple:0.4;light_meal:0.3;beverage:0.3``.
Missing values fall back to the defaults of ``default_project``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Union

import pandas as pd

from .project_models import Project, default_project

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
TEMPLATE_PATH = DATA_DIR / "template.csv"

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "store_name", "store", "project_name", "store_id", "store_code"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_passenger_flow", "passenger_flow", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity_coefficient": ("price_elasticity_coefficient", "price_elasticity"),
    "category_influence_factor": ("category_influence_factor", "category_influence"),
}

RATE_FIELDS = frozenset({
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
})
TEXT_FIELDS = frozenset({"name", "city", "area", "business_circle_type"})
CATEGORY_SUFFIX_PATTERN = re.compile(r"_(ratio|proportion|share)$")


@dataclass
class CsvImport:
    """Record describing one CSV import operation."""

    source_file_path: str
    template_path: str
    imported_at: datetime
    record_count: int
    skipped_rows: int = 0
    missing_columns: list[str] = field(default_factory=list)


def _normalise_header(column: Any) -> str:
    text = str(column).strip().lower()
    normalised = re.sub(r"[^0-9a-z]+", "_", text).strip("_")
    return normalised or str(column).strip()


def _to_float(text: Any, default: float) -> float:
    raw = str(text).strip()
    if not raw or raw.lower() in {"nan", "none", "null", "-"}:
        return float(default)
    is_percent = raw.endswith("%")
    cleaned = raw.rstrip("%").replace(",", "").strip()
    try:
        value = float(cleaned)
    except ValueError:
        return float(default)
    return value / 100.0 if is_percent else value


def _unique_name(name: str, used: set[str]) -> str:
    candidate = name
    counter = 2
    while candidate in used:
        candidate = f"{name}_{counter}"
        counter += 1
    used.add(candidate)
    return candidate


def _category_columns(normalised_to_original: dict[str, str]) -> list[tuple[str, str]]:
    reserved = {alias for aliases in FIELD_ALIASES.values() for alias in aliases}
    result: list[tuple[str, str]] = []
    for norm, original in normalised_to_original.items():
        if not norm.startswith("category_") or norm in reserved:
            continue
        category = CATEGORY_SUFFIX_PATTERN.sub("", norm[len("category_"):])
        if category:
            result.append((original, category))
    return result


def _row_categories(
    row: pd.Series,
    category_columns: list[tuple[str, str]],
    categories_column: Optional[str],
) -> Optional[dict[str, float]]:
    categories: dict[str, float] = {}
    for original, category in category_columns:
        value = _to_float(row[original], 0.0)
        if value > 0:
            categories[category] = value
    if categories_column is not None:
        for part in re.split(r"[;|]", str(row[categories_column])):
            if ":" not in part:
                continue
            category, _, text = part.rpartition(":")
            category = category.strip()
            value = _to_float(text, 0.0)
            if category and value > 0:
                categories[category] = value
    if not categories:
        return None
    total = sum(categories.values())
    if total > 1.5:
        categories = {key: value / 100.0 for key, value in categories.items()}
    return categories


def import_projects_from_csv(
    csv_path: Union[str, Path],
    template_path: Union[str, Path, None] = TEMPLATE_PATH,
) -> tuple[list[Project], CsvImport]:
    """Import projects from a CSV file.

    Returns the list of imported projects and a CsvImport record. Completely
    blank rows are skipped. Raises FileNotFoundError if the CSV does not exist.
    """
    source = Path(csv_path)
    if not source.exists():
        raise FileNotFoundError(f"CSV file not found: {source}")

    frame = pd.read_csv(source, dtype=str, keep_default_na=False, encoding="utf-8-sig")

    normalised_to_original: dict[str, str] = {}
    for original in frame.columns:
        normalised_to_original.setdefault(_normalise_header(original), original)

    column_for_field: dict[str, str] = {}
    for fld, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in normalised_to_original:
                column_for_field[fld] = normalised_to_original[alias]
                break

    category_columns = _category_columns(normalised_to_original)
    categories_column = normalised_to_original.get("categories")
    missing = [fld for fld in FIELD_ALIASES if fld not in column_for_field]

    projects: list[Project] = []
    used_names: set[str] = set()
    skipped = 0

    for position, row in frame.iterrows():
        if all(not str(value).strip() for value in row.values):
            skipped += 1
            continue

        def raw(fld: str) -> str:
            column = column_for_field.get(fld)
            return str(row[column]).strip() if column is not None else ""

        name = _unique_name(raw("name") or f"Store_{int(position) + 1}", used_names)
        data = default_project(name).to_dict()

        for fld in FIELD_ALIASES:
            if fld == "name":
                continue
            text = raw(fld)
            if fld in TEXT_FIELDS:
                if text:
                    data[fld] = text
                continue
            value = _to_float(text, data[fld]) if text else data[fld]
            if fld in RATE_FIELDS and value > 1.0:
                value = value / 100.0
            data[fld] = value

        categories = _row_categories(row, category_columns, categories_column)
        if categories is not None:
            data["categories"] = categories

        data["name"] = name
        data["file_path"] = ""
        data["created_at"] = None
        data["last_modified_at"] = None
        projects.append(Project.from_dict(data))

    template_text = str(template_path) if template_path is not None else ""
    record = CsvImport(
        source_file_path=str(source),
        template_path=template_text,
        imported_at=datetime.now(),
        record_count=len(projects),
        skipped_rows=skipped,
        missing_columns=missing,
    )
    return projects, record
