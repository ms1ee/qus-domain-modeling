"""Bulk import of projects from CSV using src/data/template.csv as the template."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
    parse_categories,
)

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)
OPTIONAL_DEFAULTS = {
    "platform_subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}
KEY_METRIC_FIELDS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "initial_investment",
)


def _normalize_header(header) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def _clean(value) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() in ("nan", "none") else text


def _to_float(value, default: float) -> float:
    text = _clean(value)
    if text == "":
        return default
    return float(text)


def _row_categories(row: dict) -> dict[str, float]:
    categories: dict[str, float] = {}
    for column, value in row.items():
        if column.startswith("category_") and _clean(value):
            categories[column[len("category_"):]] = float(_clean(value))
    if categories:
        return categories
    raw = _clean(row.get("categories"))
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return {str(key): float(val) for key, val in data.items()}
    except json.JSONDecodeError:
        return parse_categories(raw)


def import_projects_from_csv(csv_path=TEMPLATE_PATH) -> list[Project]:
    """Read projects from a CSV file.

    Column names are matched case-insensitively against the Project field names.
    Category proportions are read from ``category_<name>`` columns (or a
    ``categories`` column holding JSON or ``name:ratio`` pairs).
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame.columns = [_normalize_header(column) for column in frame.columns]

    projects: list[Project] = []
    for row_number, row in enumerate(frame.to_dict(orient="records"), start=1):
        try:
            kwargs: dict = {}
            for name in TEXT_FIELDS:
                kwargs[name] = _clean(row.get(name, ""))
            for name in NUMERIC_FIELDS:
                kwargs[name] = _to_float(row.get(name), OPTIONAL_DEFAULTS.get(name, 0.0))
            kwargs["name"] = kwargs["name"] or f"project_{row_number}"
            kwargs["categories"] = _row_categories(row)
            projects.append(Project(**kwargs))
        except (ValueError, TypeError) as exc:
            raise ValueError(f"CSV row {row_number}: {exc}") from exc
    return projects


def extract_key_metrics(project: Project) -> dict:
    """Extract the key metrics that are summarised after an import."""
    metrics = {name: getattr(project, name) for name in KEY_METRIC_FIELDS}
    metrics["categories"] = {
        key: round(value, 4) for key, value in project.category_proportions().items()
    }
    return metrics
