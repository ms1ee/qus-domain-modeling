"""Bulk project import from CSV, using src/data/template.csv as the template.

Column headers are matched case-insensitively and with common aliases; unknown
columns are ignored. Category ratios are read either from columns named
``category_<name>`` / ``cat_<name>`` or from a single ``categories`` column
written as ``name:ratio;name:ratio``. Ratio cells accept fractions (0.3),
percent strings (30%) or whole percentages (30), which are converted to
fractions automatically.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
)

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

REQUIRED_NUMERIC = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
)
OPTIONAL_NUMERIC = {
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence": DEFAULT_CATEGORY_INFLUENCE,
}
TEXT_DEFAULTS = {
    "city": "Unknown",
    "area": "Unknown",
    "business_circle_type": "residential",
}
RATIO_FIELDS = {
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "conversion_rate",
    "subsidy_rate",
}
FIELD_ALIASES = {
    "name": ("store_name", "project_name", "project"),
    "city": (),
    "area": ("region", "district"),
    "business_circle_type": ("business_district_type", "circle_type", "business_circle"),
    "longitude": ("lng", "lon"),
    "latitude": ("lat",),
    "avg_item_price": ("average_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_traffic", "daily_exposure"),
    "conversion_rate": ("in_store_conversion", "conversion"),
    "ingredient_cost_ratio": ("ingredient_ratio",),
    "packaging_cost_ratio": ("packaging_ratio",),
    "monthly_rent": ("rent",),
    "monthly_labor_cost": ("labor_cost", "labor"),
    "monthly_marketing_cost": ("marketing_cost", "marketing"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee",),
    "initial_investment": ("investment",),
    "subsidy_rate": ("platform_subsidy_rate",),
    "price_elasticity": ("elasticity",),
    "category_influence": (),
}


def _normalize_header(header: str) -> str:
    return header.strip().lower().replace(" ", "_").replace("-", "_")


def _to_float(text: str, label: str) -> float:
    cleaned = str(text).strip().replace(",", "")
    is_percent = cleaned.endswith("%")
    if is_percent:
        cleaned = cleaned[:-1].strip()
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"'{label}' is not a number: '{text}'") from exc
    return value / 100.0 if is_percent else value


def _normalize_ratio(field: str, value: float) -> float:
    if field in RATIO_FIELDS and 1.0 < value <= 100.0:
        return value / 100.0
    return value


def parse_category_text(text: str) -> dict[str, float]:
    """Parse 'name:ratio;name:ratio' (or comma separated) into a normalized dict."""
    result: dict[str, float] = {}
    for part in re.split(r"[;,]", text or ""):
        part = part.strip()
        if not part:
            continue
        separator = ":" if ":" in part else ("=" if "=" in part else None)
        if separator is None:
            raise ValueError(f"Invalid category entry '{part}', expected name:ratio")
        name, _, value_text = part.partition(separator)
        name = name.strip()
        if not name:
            raise ValueError(f"Category name missing in '{part}'")
        value = _to_float(value_text, name)
        if value < 0:
            raise ValueError(f"Category '{name}' ratio must not be negative")
        result[name] = value
    if not result:
        raise ValueError("No category ratios provided")
    total = sum(result.values())
    if total <= 0:
        raise ValueError("Category ratios must sum to a positive value")
    if abs(total - 1.0) > 1e-9:
        result = {name: value / total for name, value in result.items()}
    return result


def _map_columns(headers: list[str]):
    normalized = {_normalize_header(h): h for h in headers if h}
    mapping: dict[str, str] = {}
    for field, aliases in FIELD_ALIASES.items():
        for candidate in (field,) + tuple(aliases):
            if candidate in normalized:
                mapping[field] = normalized[candidate]
                break
    category_columns = []
    categories_column = None
    for norm, original in normalized.items():
        if norm.startswith("category_") or norm.startswith("cat_"):
            prefix_len = len("category_") if norm.startswith("category_") else len("cat_")
            category_columns.append((norm[prefix_len:], original))
        elif norm == "categories":
            categories_column = original
    return mapping, category_columns, categories_column


def _cell(row: dict, mapping: dict, field: str) -> str:
    header = mapping.get(field)
    if header is None:
        return ""
    return (row.get(header) or "").strip()


def _row_to_project(row, row_index, mapping, category_columns, categories_column) -> Project:
    kwargs: dict = {}
    kwargs["name"] = _cell(row, mapping, "name") or f"store_{row_index}"
    for field, default in TEXT_DEFAULTS.items():
        kwargs[field] = _cell(row, mapping, field) or default

    for field in REQUIRED_NUMERIC:
        raw = _cell(row, mapping, field)
        if not raw:
            raise ValueError(f"'{field}' is empty")
        kwargs[field] = _normalize_ratio(field, _to_float(raw, field))

    for field, default in OPTIONAL_NUMERIC.items():
        raw = _cell(row, mapping, field)
        if raw:
            kwargs[field] = _normalize_ratio(field, _to_float(raw, field))
        else:
            kwargs[field] = default

    categories: dict[str, float] = {}
    for category_name, header in category_columns:
        raw = (row.get(header) or "").strip()
        if raw:
            value = _to_float(raw, header)
            if value > 0:
                categories[category_name] = value
    if not categories and categories_column is not None:
        raw = (row.get(categories_column) or "").strip()
        if raw:
            categories = parse_category_text(raw)
    if categories:
        total = sum(categories.values())
        categories = {name: value / total for name, value in categories.items()}
    else:
        categories = {"main": 1.0}
    kwargs["categories"] = categories
    return Project(**kwargs)


def read_template_columns(path: Path | None = None) -> list[str]:
    """Return the header row of the import template."""
    path = Path(path) if path else TEMPLATE_PATH
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        return next(reader, [])


def import_projects_from_csv(path: Path | str | None = None) -> list[Project]:
    """Read projects from a CSV file, extracting the key metrics of each row."""
    path = Path(path) if path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    projects: list[Project] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []
        mapping, category_columns, categories_column = _map_columns(headers)
        missing = [field for field in REQUIRED_NUMERIC if field not in mapping]
        if missing:
            raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")
        for row_number, row in enumerate(reader, start=2):
            if not any((value or "").strip() for value in row.values()):
                continue
            try:
                project = _row_to_project(
                    row,
                    len(projects) + 1,
                    mapping,
                    category_columns,
                    categories_column,
                )
            except ValueError as exc:
                raise ValueError(f"Row {row_number}: {exc}") from exc
            projects.append(project)
    return projects
