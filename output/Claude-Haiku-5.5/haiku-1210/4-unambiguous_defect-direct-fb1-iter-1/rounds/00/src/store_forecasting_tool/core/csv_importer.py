"""Bulk CSV import using src/data/template.csv as the reference template.

Headers are normalised (lower case, spaces/hyphens replaced by underscores) and
matched against known aliases of each project field. Category ratios can be given
either as columns prefixed with 'category_' / 'cat_' (e.g. category_staple = 40%)
or as a single 'categories' column such as 'staple:40%;main:30%;drink:30%'.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .project_models import (
    RATIO_FIELDS,
    TEMPLATE_CSV_PATH,
    Project,
    parse_categories,
)

COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "store_name", "store", "project_name", "project"),
    "city": ("city",),
    "area": ("area", "region", "region_name", "district_region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "district_type",
        "circle_type",
    ),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "average_price", "unit_price", "item_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic", "customer_flow", "exposure_base"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate", "conversion"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent", "rent_monthly"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "monthly_marketing", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee", "platform_rate"),
    "initial_investment": ("initial_investment", "investment", "capex"),
}

TEXT_DEFAULTS: dict[str, str] = {
    "city": "",
    "area": "",
    "business_circle_type": "other",
}

CATEGORY_PREFIXES: tuple[str, ...] = ("category_", "cat_")
MISSING_TOKENS = {"", "nan", "none", "null", "n/a", "na", "-"}


def _normalise_header(header: object) -> str:
    text = str(header).strip().lower()
    text = re.sub(r"[\s\-/]+", "_", text)
    text = re.sub(r"[^\w]", "", text)
    return text.strip("_")


def _to_number(raw: object) -> float | None:
    text = str(raw).strip().replace(",", "")
    if text.lower() in MISSING_TOKENS:
        return None
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"Cannot parse numeric value '{raw}'") from exc
    return value / 100.0 if is_percent else value


def read_template_rows(path: Path | str = TEMPLATE_CSV_PATH) -> tuple[list[str], list[dict]]:
    """Read the CSV file and return (normalised headers, list of row dicts)."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"CSV file not found: {file_path}")
    frame = pd.read_csv(file_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalise_header(c) for c in frame.columns]
    headers = list(frame.columns)
    rows = [{k: ("" if v is None else str(v)) for k, v in rec.items()} for rec in frame.to_dict("records")]
    return headers, rows


def _resolve_columns(headers: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for field, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in headers:
                mapping[field] = alias
                break
    return mapping


def import_project_from_csv(path: Path | str = TEMPLATE_CSV_PATH, row_index: int = 0) -> Project:
    """Extract key metrics from one CSV row and build a Project.

    Raises ValueError when required columns are missing or values cannot be parsed.
    """
    headers, rows = read_template_rows(path)
    if not rows:
        raise ValueError("The CSV file contains no data rows.")
    if not 0 <= row_index < len(rows):
        raise ValueError(f"Row index {row_index} is out of range (0..{len(rows) - 1}).")
    row = rows[row_index]
    mapping = _resolve_columns(headers)

    numeric_required = [f for f in COLUMN_ALIASES if f not in TEXT_DEFAULTS and f != "name"]
    missing = [f for f in numeric_required if f not in mapping]
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

    values: dict[str, object] = {}
    for field in numeric_required:
        number = _to_number(row[mapping[field]])
        if number is None:
            raise ValueError(f"Required value for '{field}' is empty in row {row_index}.")
        if field in RATIO_FIELDS and 1.0 < number <= 100.0:
            number /= 100.0  # ratio given as plain percentage, e.g. 35 instead of 0.35
        values[field] = number

    for field, default in TEXT_DEFAULTS.items():
        if field in mapping and str(row[mapping[field]]).strip():
            values[field] = str(row[mapping[field]]).strip()
        else:
            values[field] = default

    name = ""
    if "name" in mapping:
        name = str(row[mapping["name"]]).strip()
    if not name:
        name = Path(path).stem + f"_row{row_index + 1}"
    values["name"] = name

    categories: dict[str, float] = {}
    for header in headers:
        for prefix in CATEGORY_PREFIXES:
            if header.startswith(prefix) and len(header) > len(prefix):
                number = _to_number(row[header])
                if number is not None:
                    categories[header[len(prefix):]] = number
                break
    if "categories" in headers and not categories:
        categories = parse_categories(row["categories"])
    if not categories:
        raise ValueError("No category ratios found (use category_<name> columns or a 'categories' column).")
    values["categories"] = categories

    return Project(
        name=values["name"],
        city=values["city"],
        area=values["area"],
        business_circle_type=values["business_circle_type"],
        longitude=values.get("longitude", 0.0),
        latitude=values.get("latitude", 0.0),
        categories=values["categories"],
        avg_item_price=values["avg_item_price"],
        daily_customers=values["daily_customers"],
        conversion_rate=values["conversion_rate"],
        ingredient_cost_ratio=values["ingredient_cost_ratio"],
        packaging_cost_ratio=values["packaging_cost_ratio"],
        monthly_rent=values["monthly_rent"],
        monthly_labor_cost=values["monthly_labor_cost"],
        monthly_marketing_cost=values["monthly_marketing_cost"],
        commission_rate=values["commission_rate"],
        platform_fee_rate=values["platform_fee_rate"],
        initial_investment=values["initial_investment"],
    )
