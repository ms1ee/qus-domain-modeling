"""Bulk import of projects from CSV files based on src/data/template.csv."""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
)

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name", "project", "store"),
    "city": ("city",),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_circle",
        "business_district_type",
        "district_type",
        "circle_type",
    ),
    "longitude": ("longitude", "lon", "lng"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price", "item_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic", "customers_per_day"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "instore_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labour_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment", "capex"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity": ("price_elasticity", "elasticity"),
    "category_influence_factor": ("category_influence_factor", "category_factor"),
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
NUMBER_FIELDS = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
    "price_elasticity",
    "category_influence_factor",
)
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)
FIELD_DEFAULTS = {
    "platform_subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE,
}

_CATEGORY_TOKENS = re.compile(r"(categor(y|ies)|cat|ratio|proportion|share|pct|percent)")


def _normalize_header(header) -> str:
    text = str(header).replace("\ufeff", "")
    text = re.sub(r"\(.*?\)", "", text).strip().lower()
    text = re.sub(r"[\s\-/]+", "_", text)
    return text.strip("_")


def _parse_number(text) -> float | None:
    raw = str(text).strip()
    if raw == "":
        return None
    raw = raw.replace(",", "").replace("%", "").replace("¥", "").replace("￥", "")
    try:
        return float(raw)
    except ValueError:
        return None


def _to_number(text, default: float) -> float:
    value = _parse_number(text)
    return default if value is None else value


def _to_ratio(text, default: float) -> float:
    value = _parse_number(text)
    if value is None:
        return default
    if value > 1:
        value /= 100.0
    return value


def _read_table(path: Path) -> pd.DataFrame:
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"Unable to decode CSV file {path}: {last_error}")


def _build_field_columns(headers: list[str]) -> dict[str, str]:
    normalized = {_normalize_header(h): h for h in headers}
    mapping: dict[str, str] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[field_name] = normalized[alias]
                break
    return mapping


def _category_columns(headers: list[str], used: set[str]) -> tuple[list[tuple[str, str]], str | None]:
    """Return ((category name, original header) pairs, optional 'categories' pairs column)."""
    category_cols: list[tuple[str, str]] = []
    pairs_col: str | None = None
    for original in headers:
        if original in used:
            continue
        norm = _normalize_header(original)
        if norm == "categories":
            pairs_col = original
        elif norm.startswith("cat"):
            cleaned = _CATEGORY_TOKENS.sub("", norm).strip("_")
            cleaned = re.sub(r"_+", "_", cleaned) or norm
            category_cols.append((cleaned, original))
    return category_cols, pairs_col


def _parse_category_pairs(text: str) -> dict[str, float]:
    result: dict[str, float] = {}
    for part in re.split(r"[;,]", str(text)):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, value = part.rsplit(":", 1)
        elif "=" in part:
            name, value = part.rsplit("=", 1)
        else:
            continue
        ratio = _to_ratio(value, 0.0)
        if name.strip() and ratio > 0:
            result[name.strip()] = ratio
    return result


def _row_value(row, column: str | None) -> str:
    if column is None:
        return ""
    return str(row.get(column, "")).strip()


def import_projects_from_csv(path: Path | str | None = None) -> list[Project]:
    """Import projects from a CSV file (defaults to src/data/template.csv).

    Column headers are matched case-insensitively against known metric aliases.
    Category ratios are read from columns whose headers start with 'category'
    or 'cat_', or from a 'categories' column with 'name:ratio' pairs.
    """
    csv_path = Path(path) if path is not None else TEMPLATE_PATH
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    table = _read_table(csv_path)
    headers = list(table.columns)
    field_columns = _build_field_columns(headers)
    used = set(field_columns.values())
    category_cols, pairs_col = _category_columns(headers, used)

    projects: list[Project] = []
    for index, row in table.iterrows():
        values = [str(v).strip() for v in row.tolist()]
        if all(v == "" for v in values):
            continue

        kwargs: dict = {}
        for field_name in TEXT_FIELDS:
            kwargs[field_name] = _row_value(row, field_columns.get(field_name))
        if not kwargs["name"]:
            kwargs["name"] = f"store_{index + 1}"

        for field_name in NUMBER_FIELDS:
            default = FIELD_DEFAULTS.get(field_name, 0.0)
            kwargs[field_name] = _to_number(_row_value(row, field_columns.get(field_name)), default)

        for field_name in RATIO_FIELDS:
            default = FIELD_DEFAULTS.get(field_name, 0.0)
            kwargs[field_name] = _to_ratio(_row_value(row, field_columns.get(field_name)), default)

        categories: dict[str, float] = {}
        for cat_name, original in category_cols:
            ratio = _to_ratio(_row_value(row, original), 0.0)
            if ratio > 0:
                categories[cat_name] = ratio
        if pairs_col is not None:
            categories.update(_parse_category_pairs(_row_value(row, pairs_col)))
        kwargs["categories"] = categories or {"default": 1.0}

        projects.append(Project(**kwargs))
    return projects
