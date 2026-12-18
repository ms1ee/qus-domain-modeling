"""Bulk project import from CSV files using ``src/data/template.csv`` as the reference template.

Column headers are normalized (lower case, non-alphanumerics replaced by underscores) and
common aliases are resolved. Category proportions can be provided either as ``category_<name>``
columns or as a single ``categories`` column such as ``Hot dishes:0.5;Drinks:0.3;Staple:0.2``.
Rates given as percentages (e.g. 35 instead of 0.35) are converted automatically.
Missing optional values fall back to defaults.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import pandas as pd

from .project_models import Project

logger = logging.getLogger(__name__)

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

DEFAULT_VALUES: dict[str, object] = {
    "city": "Unknown",
    "area": "Unknown",
    "business_circle_type": "Mixed",
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 30.0,
    "daily_customers": 1000.0,
    "conversion_rate": 0.25,
    "ingredient_cost_ratio": 0.35,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 60000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.05,
    "platform_fee_rate": 0.06,
    "initial_investment": 800000.0,
}

NUMERIC_FIELDS: tuple[str, ...] = (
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

RATE_FIELDS: frozenset[str] = frozenset(
    {
        "conversion_rate",
        "ingredient_cost_ratio",
        "packaging_cost_ratio",
        "commission_rate",
        "platform_fee_rate",
    }
)

ALIASES: dict[str, str] = {
    "store_name": "name",
    "store": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "business_circle": "business_circle_type",
    "lng": "longitude",
    "lon": "longitude",
    "lat": "latitude",
    "unit_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "avg_price": "avg_item_price",
    "customers_per_day": "daily_customers",
    "daily_passing_customers": "daily_customers",
    "order_conversion_rate": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
}


def _normalize_header(header: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _to_float(raw: object, default: float | None, is_rate: bool = False) -> float | None:
    if raw is None:
        return default
    text = str(raw).strip().replace(",", "")
    if text == "":
        return default
    try:
        value = float(text)
    except ValueError:
        logger.warning("Could not parse numeric value %r; using default %r.", raw, default)
        return default
    if is_rate and value > 1.0:
        value = value / 100.0
    return value


def _parse_categories(text: str) -> dict[str, float]:
    categories: dict[str, float] = {}
    for part in re.split(r"[;|]", text):
        if ":" not in part:
            continue
        name, ratio = part.rsplit(":", 1)
        try:
            categories[name.strip()] = float(ratio)
        except ValueError:
            logger.warning("Ignoring malformed category entry %r.", part)
    return categories


def _cell(row: pd.Series, column: str) -> str:
    if column not in row.index:
        return ""
    value = row[column]
    return "" if value is None else str(value).strip()


def load_template_columns(template_path: str | Path = TEMPLATE_PATH) -> list[str]:
    """Return the normalized column names defined by the import template."""
    path = Path(template_path)
    if not path.exists():
        return []
    frame = pd.read_csv(path, nrows=0)
    return [_normalize_header(column) for column in frame.columns]


def import_projects_from_csv(
    csv_path: str | Path,
    template_path: str | Path = TEMPLATE_PATH,
) -> list[Project]:
    """Import one Project per non-empty CSV row.

    Key metrics are extracted automatically; columns missing from the file use defaults
    and are reported in the log.
    """
    source = Path(csv_path)
    if not source.exists():
        raise FileNotFoundError(f"CSV file not found: {source}")

    frame = pd.read_csv(source, dtype=str, keep_default_na=False)
    frame.columns = [ALIASES.get(_normalize_header(c), _normalize_header(c)) for c in frame.columns]

    template_columns = load_template_columns(template_path)
    if template_columns:
        template_fields = [
            ALIASES.get(column, column) for column in template_columns
        ]
        missing_template = [f for f in template_fields if f in DEFAULT_VALUES and f not in frame.columns]
        if missing_template:
            logger.warning("Columns missing from CSV, defaults used: %s", ", ".join(missing_template))
    else:
        missing_defaults = [f for f in DEFAULT_VALUES if f not in frame.columns]
        if missing_defaults:
            logger.warning("Columns missing from CSV, defaults used: %s", ", ".join(missing_defaults))

    category_columns = [c for c in frame.columns if c.startswith("category_")]
    projects: list[Project] = []

    for index, row in frame.iterrows():
        if all(str(value).strip() == "" for value in row.values):
            continue

        name = _cell(row, "name") or f"store_{index + 1}"

        categories: dict[str, float] = {}
        if "categories" in frame.columns:
            categories.update(_parse_categories(_cell(row, "categories")))
        for column in category_columns:
            ratio = _to_float(row[column], None)
            if ratio is not None:
                categories[column[len("category_"):].replace("_", " ")] = ratio
        if categories:
            total = sum(categories.values())
            if total > 0:
                categories = {key: value / total for key, value in categories.items()}
        else:
            categories = {"General": 1.0}

        values: dict[str, object] = {}
        for field_name in ("city", "area", "business_circle_type"):
            values[field_name] = _cell(row, field_name) or str(DEFAULT_VALUES[field_name])
        for field_name in NUMERIC_FIELDS:
            default = float(DEFAULT_VALUES[field_name])
            values[field_name] = _to_float(
                _cell(row, field_name), default, is_rate=field_name in RATE_FIELDS
            )

        projects.append(Project(name=name, categories=categories, **values))

    if not projects:
        raise ValueError(f"No project rows found in {source}")
    return projects
