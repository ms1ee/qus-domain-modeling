"""CSV bulk import using src/data/template.csv as the template."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import PROJECT_FIELDS, NUMERIC_FIELDS, OPTIONAL_FIELDS, Project
from .validation import check_project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type", "circle_type"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "subsidy_rate": ("subsidy_rate", "platform_subsidy_rate"),
    "price_elasticity": ("price_elasticity", "price_elasticity_coefficient"),
    "category_influence_factor": ("category_influence_factor", "category_factor"),
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


def _normalize(column: Any) -> str:
    return str(column).strip().lower().replace(" ", "_").replace("-", "_")


def _pick(row: dict[str, Any], aliases: tuple[str, ...]) -> str | None:
    for alias in aliases:
        if alias in row and str(row[alias]).strip() != "":
            return str(row[alias]).strip()
    return None


def _parse_categories(row: dict[str, Any]) -> dict[str, float]:
    categories: dict[str, float] = {}
    for column, raw in row.items():
        if column.startswith("category_") and str(raw).strip():
            categories[column[len("category_"):]] = float(raw)
    if not categories:
        text = str(row.get("categories", "")).strip()
        for part in filter(None, text.split(";")):
            if ":" not in part:
                raise ValueError(f"invalid category entry '{part}' (expected name:ratio)")
            name, ratio = part.split(":", 1)
            categories[name.strip()] = float(ratio)
    if categories and sum(categories.values()) > 1.5:
        categories = {k: v / 100.0 for k, v in categories.items()}
    return categories


def _row_to_project(row: dict[str, Any]) -> Project:
    kwargs: dict[str, Any] = {}
    for field, aliases in FIELD_ALIASES.items():
        raw = _pick(row, aliases)
        if raw is None:
            continue
        kwargs[field] = raw if field in TEXT_FIELDS else float(raw)

    required = [f for f in PROJECT_FIELDS if f != "categories"]
    missing = [f for f in required if f not in kwargs]
    if missing:
        raise ValueError(f"missing values for: {', '.join(missing)}")

    categories = _parse_categories(row)
    if not categories:
        raise ValueError("no category proportions found")
    kwargs["categories"] = categories
    return Project(**kwargs)


def import_projects_from_csv(csv_path: str | Path, strict: bool = False) -> list[Project]:
    """Import projects from a CSV file. Key metrics are extracted by column name.

    Invalid rows are skipped with a warning, or raise ValueError when strict is True.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    frame.columns = [_normalize(c) for c in frame.columns]

    projects: list[Project] = []
    for position, row in enumerate(frame.to_dict(orient="records"), start=2):
        try:
            project = _row_to_project(row)
            report = check_project(project)
            if report["errors"]:
                raise ValueError("; ".join(report["errors"]))
        except (ValueError, KeyError) as exc:
            message = f"CSV row {position} skipped: {exc}"
            if strict:
                raise ValueError(message) from exc
            warnings.warn(message)
            continue
        projects.append(project)
    return projects
