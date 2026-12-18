"""Bulk import of projects from CSV files using src/data/template.csv as the template."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

import pandas as pd

from .project_models import DEFAULT_PRICE_ELASTICITY, DEFAULT_SUBSIDY_RATE, Project
from .validation import validate_project

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
TEMPLATE_PATH = DATA_DIR / "template.csv"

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
)
OPTIONAL_NUMERIC_FIELDS = ("subsidy_rate", "price_elasticity")
CATEGORY_FIELD = "categories"

COLUMN_ALIASES: Dict[str, tuple] = {
    "area": ("region",),
    "business_circle_type": ("business_district_type", "district_type"),
    "avg_item_price": ("unit_price", "average_price"),
    "daily_customers": ("daily_customer_flow", "daily_exposure"),
    "conversion_rate": ("in_store_conversion_rate",),
    "ingredient_cost_ratio": ("ingredient_ratio",),
    "packaging_cost_ratio": ("packaging_ratio",),
    "monthly_rent": ("rent",),
    "monthly_labor_cost": ("labor_cost", "labor"),
    "monthly_marketing_cost": ("marketing_cost", "promotion_cost"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee",),
    "initial_investment": ("investment",),
    CATEGORY_FIELD: ("category_composition", "category_proportions"),
}

ALL_FIELDS = TEXT_FIELDS + NUMERIC_FIELDS + OPTIONAL_NUMERIC_FIELDS + (CATEGORY_FIELD,)


def _normalize_header(header: Any) -> str:
    return str(header).strip().lower().replace(" ", "_").replace("-", "_")


def parse_categories(text: str) -> Dict[str, float]:
    """Parse ``"Rice:0.5;Noodles:0.3;Drinks:0.2"`` into a name -> ratio dictionary."""
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", (text or "").strip()):
        part = part.strip()
        if not part:
            continue
        separator = ":" if ":" in part else "="
        if separator not in part:
            raise ValueError(f"invalid category entry '{part}', expected name:ratio")
        name, ratio_text = part.split(separator, 1)
        ratio_text = ratio_text.strip()
        if ratio_text.endswith("%"):
            ratio = float(ratio_text[:-1]) / 100.0
        else:
            ratio = float(ratio_text)
        if not name.strip():
            raise ValueError(f"category name is empty in '{part}'")
        result[name.strip()] = ratio
    return result


def _column_map(columns) -> Dict[str, str]:
    normalized = {_normalize_header(column): column for column in columns}
    mapping: Dict[str, str] = {}
    for field in ALL_FIELDS:
        for candidate in (field,) + COLUMN_ALIASES.get(field, ()):
            if candidate in normalized:
                mapping[field] = normalized[candidate]
                break
    return mapping


def _row_to_project(row: Mapping[str, Any], column_map: Mapping[str, str]) -> Project:
    def get(field: str) -> str:
        column = column_map.get(field)
        if column is None:
            return ""
        value = row[column]
        return "" if value is None else str(value).strip()

    name = get("name")
    if not name:
        raise ValueError("store name is empty")

    numbers: Dict[str, float] = {}
    for field in NUMERIC_FIELDS:
        text = get(field)
        if text == "":
            numbers[field] = 0.0
            continue
        try:
            numbers[field] = float(text.replace(",", ""))
        except ValueError:
            raise ValueError(f"{field} must be numeric, got '{text}'")

    categories_text = get(CATEGORY_FIELD)
    categories = parse_categories(categories_text) if categories_text else {"general": 1.0}

    project = Project(
        name=name,
        city=get("city"),
        area=get("area"),
        business_circle_type=get("business_circle_type"),
        categories=categories,
        **numbers,
    )

    for field in OPTIONAL_NUMERIC_FIELDS:
        text = get(field)
        if text == "":
            continue
        try:
            setattr(project, field, float(text))
        except ValueError:
            raise ValueError(f"{field} must be numeric, got '{text}'")
    if not get("subsidy_rate"):
        project.subsidy_rate = DEFAULT_SUBSIDY_RATE
    if not get("price_elasticity"):
        project.price_elasticity = DEFAULT_PRICE_ELASTICITY
    return project


def import_csv(csv_path: "Path | str" = TEMPLATE_PATH) -> Dict[str, Any]:
    """Import projects from a CSV file.

    Returns a dictionary with:
        ``projects``      - list of valid Project objects
        ``errors``        - messages for rows that were skipped
        ``warnings``      - warnings for imported rows
        ``import_record`` - DataImport record (sourceFile, templatePath, importedRowCount, importedAt)
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    column_map = _column_map(frame.columns)
    if "name" not in column_map:
        raise ValueError("the CSV file must contain a 'name' column")

    projects: List[Project] = []
    errors: List[str] = []
    warnings: List[str] = []
    for index, row in frame.iterrows():
        line_no = int(index) + 2  # header is line 1
        try:
            project = _row_to_project(row, column_map)
        except ValueError as exc:
            errors.append(f"row {line_no}: {exc}")
            continue
        row_errors, row_warnings = validate_project(project)
        if row_errors:
            errors.append(f"row {line_no} ({project.name}): " + "; ".join(row_errors))
            continue
        warnings.extend(f"row {line_no} ({project.name}): {w}" for w in row_warnings)
        projects.append(project)

    record = {
        "sourceFile": str(path),
        "templatePath": str(TEMPLATE_PATH),
        "importedRowCount": len(projects),
        "importedAt": datetime.now().isoformat(timespec="seconds"),
    }
    return {
        "projects": projects,
        "errors": errors,
        "warnings": warnings,
        "import_record": record,
    }
