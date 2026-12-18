"""Bulk import of store projects from CSV using the template file."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Union

import pandas as pd

from .project_models import Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "store_name", "project_name", "store"],
    "city": ["city"],
    "area": ["area", "region"],
    "business_circle_type": [
        "business_circle_type",
        "business_district_type",
        "business_district",
        "business_circle",
    ],
    "longitude": ["longitude", "lng", "lon"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "unit_price", "avg_price"],
    "daily_customers": ["daily_customers", "daily_exposure", "daily_traffic", "exposure"],
    "conversion_rate": ["conversion_rate", "order_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "monthly_labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "monthly_marketing"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment"],
}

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

REQUIRED_FIELDS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "initial_investment",
)

RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


def _normalise_header(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _parse_number(raw: str, field: str, row_number: int) -> Optional[float]:
    text = str(raw).strip()
    if text == "":
        return None
    is_percent = text.endswith("%")
    text = text.rstrip("%").replace(",", "").strip()
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(
            f"Row {row_number}: '{raw}' is not a valid number for '{field}'."
        ) from exc
    return value / 100.0 if is_percent else value


def _parse_categories_text(text: str, row_number: int) -> Dict[str, float]:
    result: Dict[str, float] = {}
    for chunk in re.split(r"[;|]", text):
        if not chunk.strip():
            continue
        parts = re.split(r"[:=]", chunk, maxsplit=1)
        if len(parts) != 2:
            raise ValueError(
                f"Row {row_number}: invalid category entry '{chunk}'; use name:proportion."
            )
        name = parts[0].strip()
        value = _parse_number(parts[1], f"categories:{name}", row_number)
        if value is None:
            continue
        result[name] = value / 100.0 if value > 1 else value
    return result


def _row_to_project(values: Dict[str, str], row_number: int) -> Project:
    def raw(field: str) -> str:
        for alias in FIELD_ALIASES[field]:
            if alias in values and values[alias].strip() != "":
                return values[alias]
        return ""

    numbers: Dict[str, float] = {}
    for field in NUMERIC_FIELDS:
        value = _parse_number(raw(field), field, row_number)
        if value is None:
            if field in REQUIRED_FIELDS:
                raise ValueError(f"Row {row_number}: required field '{field}' is missing.")
            value = 0.0
        if field in RATE_FIELDS and value > 1:
            value = value / 100.0
        numbers[field] = value

    categories: Dict[str, float] = {}
    for column, text in values.items():
        if not str(text).strip():
            continue
        if column.startswith("category_"):
            name = column[len("category_"):]
            share = _parse_number(text, column, row_number)
            if share is not None and share > 0:
                categories[name] = share / 100.0 if share > 1 else share
        elif column in ("categories", "category_composition"):
            categories.update(_parse_categories_text(text, row_number))

    name = raw("name").strip() or f"store_row_{row_number}"
    return Project(
        name=name,
        city=raw("city").strip(),
        area=raw("area").strip(),
        business_circle_type=raw("business_circle_type").strip(),
        longitude=numbers["longitude"],
        latitude=numbers["latitude"],
        categories=categories,
        avg_item_price=numbers["avg_item_price"],
        daily_customers=numbers["daily_customers"],
        conversion_rate=numbers["conversion_rate"],
        ingredient_cost_ratio=numbers["ingredient_cost_ratio"],
        packaging_cost_ratio=numbers["packaging_cost_ratio"],
        monthly_rent=numbers["monthly_rent"],
        monthly_labor_cost=numbers["monthly_labor_cost"],
        monthly_marketing_cost=numbers["monthly_marketing_cost"],
        commission_rate=numbers["commission_rate"],
        platform_fee_rate=numbers["platform_fee_rate"],
        initial_investment=numbers["initial_investment"],
    )


def import_projects_from_csv(file_path: Union[str, Path] = TEMPLATE_PATH) -> List[Project]:
    """Import store projects from a CSV file.

    Column headers are normalised (lower case, underscores) and matched to the
    project fields through known aliases. Category proportions are read from
    ``category_<name>`` columns or a ``categories`` column such as
    ``coffee:0.4;tea:0.6``. Percent-formatted values are converted to fractions.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalise_header(column) for column in frame.columns]

    projects: List[Project] = []
    for position, record in enumerate(frame.to_dict(orient="records"), start=2):
        values = {str(key): ("" if value is None else str(value)) for key, value in record.items()}
        if all(not value.strip() for value in values.values()):
            continue
        projects.append(_row_to_project(values, position))

    if not projects:
        raise ValueError(f"No data rows found in {path}")
    return projects
