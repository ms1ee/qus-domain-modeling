"""Bulk project import from CSV (template: src/data/template.csv)."""
from __future__ import annotations

import re
from dataclasses import fields
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from .project_models import Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

PROJECT_FIELDS = frozenset(f.name for f in fields(Project))
TEXT_FIELDS = frozenset({"name", "city", "area", "business_circle_type"})
RATIO_FIELDS = frozenset({
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
})

HEADER_ALIASES = {
    "store_name": "name",
    "store": "name",
    "project_name": "name",
    "city_name": "city",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_district": "business_circle_type",
    "circle_type": "business_circle_type",
    "lng": "longitude",
    "lon": "longitude",
    "lat": "latitude",
    "avg_price": "avg_item_price",
    "average_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_customer": "daily_customers",
    "cvr": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "monthly_labor": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "monthly_marketing": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
    "initial_cost": "initial_investment",
    "subsidy_rate": "platform_subsidy_rate",
    "elasticity": "price_elasticity",
}

CATEGORY_PREFIXES = ("category_", "category:", "category-", "category ", "cat_", "cat:")


def _normalize_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _map_header(header: str) -> Tuple[Optional[str], Optional[str]]:
    """Map a CSV header to (kind, key): kind is 'field', 'category', 'categories' or None."""
    raw = str(header).strip()
    normalized = _normalize_header(raw)
    if normalized == "categories":
        return ("categories", None)
    if normalized in PROJECT_FIELDS:
        return ("field", normalized)
    if normalized in HEADER_ALIASES:
        return ("field", HEADER_ALIASES[normalized])
    for prefix in CATEGORY_PREFIXES:
        if raw.lower().startswith(prefix) and len(raw) > len(prefix):
            return ("category", raw[len(prefix):].strip())
    return (None, None)


def _parse_number(raw: str, is_ratio: bool) -> float:
    """Parse a numeric cell. Ratios given as percentages (or >1) are divided by 100."""
    text = str(raw).strip()
    has_percent = text.endswith("%")
    cleaned = text.replace("%", "").replace(",", "").strip()
    value = float(cleaned)
    if is_ratio and (has_percent or value > 1.0):
        value /= 100.0
    return value


def _parse_category_string(raw: str) -> Dict[str, float]:
    """Parse 'main:0.5;drink:0.3' style category strings."""
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", raw):
        if not part.strip():
            continue
        if ":" not in part:
            raise ValueError(f"invalid category entry '{part}'")
        name, ratio = part.split(":", 1)
        result[name.strip()] = _parse_number(ratio, True)
    return result


def _read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="gbk")


def _row_to_project(
    row: Dict[str, object], mapping: Dict[str, Tuple[Optional[str], Optional[str]]], row_no: int
) -> Tuple[Optional[Project], List[str]]:
    values: Dict[str, object] = {}
    categories: Dict[str, float] = {}
    warnings: List[str] = []
    for header, (kind, key) in mapping.items():
        raw = str(row.get(header, "")).strip()
        if kind is None or raw == "":
            continue
        try:
            if kind == "field":
                if key in TEXT_FIELDS:
                    values[key] = raw
                else:
                    values[key] = _parse_number(raw, key in RATIO_FIELDS)
            elif kind == "category":
                categories[key] = _parse_number(raw, True)
            elif kind == "categories":
                categories.update(_parse_category_string(raw))
        except ValueError:
            warnings.append(f"row {row_no}: could not parse '{raw}' in column '{header}'")
    if not values and not categories:
        return None, warnings
    if "name" not in values:
        values["name"] = f"store_{row_no}"
    if categories:
        values["categories"] = categories
    return Project(**values), warnings


def import_projects_from_csv(path: Optional[Union[str, Path]] = None) -> Tuple[List[Project], List[str]]:
    """Import projects from CSV.

    Returns (projects, warnings). Column names are matched to Project fields
    (with common aliases); category columns are named 'category_<name>' or
    given as a single 'categories' column such as 'main:0.5;drink:0.3'.
    """
    csv_path = Path(path) if path else TEMPLATE_PATH
    frame = _read_csv(csv_path)
    mapping = {str(column): _map_header(str(column)) for column in frame.columns}
    projects: List[Project] = []
    warnings: List[str] = []
    for row_no, row in enumerate(frame.to_dict(orient="records"), start=2):
        if all(str(value).strip() == "" for value in row.values()):
            continue
        project, row_warnings = _row_to_project(row, mapping, row_no)
        warnings.extend(row_warnings)
        if project is not None:
            projects.append(project)
    return projects, warnings


def extract_key_metrics(project: Project) -> dict:
    """Key metrics automatically extracted from an imported project."""
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    return {
        "name": project.name,
        "city": project.city,
        "area": project.area,
        "business_circle_type": project.business_circle_type,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "initial_investment": project.initial_investment,
        "variable_cost_ratio": round(variable_ratio, 4),
    }
