"""Bulk project import from CSV, using src/data/template.csv as the template.

Columns are matched by normalized header name (lower case, non-alphanumeric
characters replaced by underscores). Each Project field is matched by its own
name or one of its aliases. Category ratios are read from columns named
``category_<name>`` (or ``cat_<name>``), or from a single ``categories`` column
written as ``Main:0.5;Side:0.3;Beverage:0.2``. Rate fields given above 1 are
interpreted as percentages.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .paths import TEMPLATE_CSV
from .project_models import Project
from .validators import validate_project

TEXT_REQUIRED = ("city", "area", "business_circle_type")
NUMERIC_FIELDS = (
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
PERCENT_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}
ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("store_name", "project_name", "store"),
    "city": ("city_name",),
    "area": ("region", "district", "area_name"),
    "business_circle_type": ("business_district_type", "district_type", "circle_type", "business_circle"),
    "longitude": ("lng", "lon", "long"),
    "latitude": ("lat",),
    "avg_item_price": ("average_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_passenger_flow", "daily_traffic", "exposure_base"),
    "conversion_rate": ("order_conversion_rate", "order_conv_rate"),
    "ingredient_cost_ratio": ("ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_ratio",),
    "monthly_rent": ("rent", "rent_monthly"),
    "monthly_labor_cost": ("labor_cost", "monthly_labor", "labor"),
    "monthly_marketing_cost": ("marketing_cost", "marketing", "monthly_marketing"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee", "platform_rate"),
    "initial_investment": ("investment", "capex", "initial_capital"),
}


def _normalize_header(column: object) -> str:
    text = str(column).replace("\ufeff", "").strip().lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _category_name(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.strip().replace("_", " ")).title()


def _map_columns(columns: list[str]) -> dict[str, str | None]:
    mapping: dict[str, str | None] = {}
    missing: list[str] = []
    for field in ("name",) + TEXT_REQUIRED + NUMERIC_FIELDS:
        candidates = (field,) + ALIASES.get(field, ())
        found = next((c for c in candidates if c in columns), None)
        if found is None and field != "name":
            missing.append(field)
        mapping[field] = found
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")
    return mapping


def _cell(row: pd.Series, column: str | None) -> str:
    if column is None:
        return ""
    value = row.get(column, "")
    if value is None:
        return ""
    return str(value).strip()


def _to_number(text: str, label: str, is_percent: bool) -> float:
    raw = text.strip()
    if not raw:
        raise ValueError(f"'{label}' is empty")
    is_pct_sign = raw.endswith("%")
    cleaned = raw.rstrip("%").replace(",", "")
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"'{label}' is not numeric: {text!r}") from exc
    if is_pct_sign:
        value /= 100.0
    elif is_percent and value > 1.0:
        value /= 100.0
    return value


def _row_to_project(
    row: pd.Series,
    mapping: dict[str, str | None],
    category_cols: list[str],
    categories_col: str | None,
    row_no: int,
) -> Project:
    values: dict[str, object] = {}
    values["name"] = _cell(row, mapping.get("name")) or f"Store_{row_no}"
    for field in TEXT_REQUIRED:
        text = _cell(row, mapping[field])
        if not text:
            raise ValueError(f"'{field}' is empty")
        values[field] = text
    for field in NUMERIC_FIELDS:
        values[field] = _to_number(_cell(row, mapping[field]), field, field in PERCENT_FIELDS)

    categories: dict[str, float] = {}
    for column in category_cols:
        text = _cell(row, column)
        if text:
            cat_name = _category_name(column.split("_", 1)[1])
            categories[cat_name] = _to_number(text, f"category {cat_name}", True)
    if categories_col:
        text = _cell(row, categories_col)
        for part in re.split(r"[;|]", text):
            if not part.strip():
                continue
            if ":" not in part:
                raise ValueError(f"invalid categories entry {part!r}; expected name:ratio")
            cat_raw, cat_value = part.split(":", 1)
            cat_name = _category_name(cat_raw)
            categories[cat_name] = _to_number(cat_value, f"category {cat_name}", True)
    if not categories:
        raise ValueError("no category ratios found")
    return Project(categories=categories, **values)  # type: ignore[arg-type]


def import_projects_from_csv(csv_path: str | Path = TEMPLATE_CSV) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file.

    Returns:
        (projects, errors): successfully imported and validated projects, and
        human-readable error messages for rejected rows.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_header(c) for c in frame.columns]
    columns = list(frame.columns)
    mapping = _map_columns(columns)
    category_cols = [c for c in columns if c.startswith(("category_", "cat_"))]
    categories_col = "categories" if "categories" in columns else None

    projects: list[Project] = []
    errors: list[str] = []
    for idx, row in frame.iterrows():
        row_no = int(idx) + 2  # account for header line
        if all(not str(v).strip() for v in row.values):
            continue
        try:
            project = _row_to_project(row, mapping, category_cols, categories_col, row_no)
        except ValueError as exc:
            errors.append(f"Row {row_no}: {exc}")
            continue
        row_errors, _ = validate_project(project)
        if row_errors:
            errors.append(f"Row {row_no}: " + "; ".join(row_errors))
            continue
        projects.append(project)
    return projects, errors
