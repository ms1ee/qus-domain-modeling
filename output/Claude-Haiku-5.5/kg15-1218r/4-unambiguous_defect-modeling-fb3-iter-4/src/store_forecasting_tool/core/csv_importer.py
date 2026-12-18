"""Bulk import of store projects from CSV, using src/data/template.csv as the template."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Union

import pandas as pd

from ..core.project_models import Project

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
TEMPLATE_PATH = DATA_DIR / "template.csv"

_FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "store_name", "store", "project_name"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type", "business_district", "circle_type"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_customers", "daily_exposure"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
_RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}
_NUMERIC_FIELDS = (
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
_OPTIONAL_SETTINGS = (
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
    "holiday_multiplier",
)


def _normalize_header(header) -> str:
    """Normalise a CSV header, e.g. 'Avg Item Price (CNY)' -> 'avg_item_price'."""
    text = str(header).strip().lower()
    text = re.sub(r"\(.*?\)", "", text)
    text = re.sub(r"[\s\-/]+", "_", text.strip())
    text = re.sub(r"[^a-z0-9_]", "", text)
    return text.strip("_")


def read_template_columns(path: Union[str, Path] = TEMPLATE_PATH) -> List[str]:
    """Return the normalised column names of the import template."""
    frame = pd.read_csv(Path(path), dtype=str, encoding="utf-8-sig", keep_default_na=False, nrows=0)
    return [_normalize_header(c) for c in frame.columns]


def _pick(row: Dict[str, str], aliases: tuple):
    for alias in aliases:
        if alias in row and str(row[alias]).strip() != "":
            return str(row[alias]).strip()
    return None


def _to_float(raw: str, field: str, line_no: int) -> float:
    text = str(raw).strip().replace(",", "")
    try:
        if text.endswith("%"):
            return float(text[:-1]) / 100.0
        return float(text)
    except ValueError as exc:
        raise ValueError(f"line {line_no}: field '{field}' is not a number: {raw!r}") from exc


def _row_to_project(row: Dict[str, str], line_no: int) -> Project:
    kwargs: Dict[str, object] = {}
    for field in _TEXT_FIELDS:
        value = _pick(row, _FIELD_ALIASES[field])
        kwargs[field] = value if value is not None else ""
    if not kwargs["name"]:
        kwargs["name"] = f"store_line_{line_no}"

    for field in _NUMERIC_FIELDS:
        raw = _pick(row, _FIELD_ALIASES[field])
        if raw is None:
            raise ValueError(f"line {line_no}: missing value for '{field}'")
        value = _to_float(raw, field, line_no)
        if field in _RATIO_FIELDS and value > 1.0:
            value = value / 100.0
        kwargs[field] = value

    categories: Dict[str, float] = {}
    for key, raw in row.items():
        if key.startswith("category_") and str(raw).strip() != "":
            categories[key[len("category_"):]] = _to_float(raw, key, line_no)
    combined = row.get("categories", "")
    if combined and str(combined).strip():
        for part in re.split(r"[;|]", str(combined)):
            if ":" in part:
                cat_name, cat_value = part.split(":", 1)
                categories[cat_name.strip()] = _to_float(cat_value, "categories", line_no)
    if not categories:
        raise ValueError(f"line {line_no}: no category proportions found")
    total = sum(categories.values())
    if total > 1.5:
        categories = {k: v / 100.0 for k, v in categories.items()}
    kwargs["categories"] = categories

    project = Project(**kwargs)
    for setting in _OPTIONAL_SETTINGS:
        raw = _pick(row, (setting,))
        if raw is not None:
            setattr(project, setting, _to_float(raw, setting, line_no))
    return project


def import_projects_from_csv(csv_path: Union[str, Path]) -> List[Project]:
    """Import projects from a CSV file, extracting the key metrics of each row."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    frame.columns = [_normalize_header(c) for c in frame.columns]
    projects: List[Project] = []
    for index, row in frame.iterrows():
        projects.append(_row_to_project(row.to_dict(), int(index) + 2))
    return projects
