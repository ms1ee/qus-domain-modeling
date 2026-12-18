"""Bulk CSV import of projects using src/data/template.csv as the template."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_models import TEMPLATE_CSV, Project

FIELD_ALIASES = {
    "region": "area",
    "district_type": "business_circle_type",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
}

REQUIRED_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
REQUIRED_NUMBER_FIELDS = (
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
OPTIONAL_NUMBER_FIELDS = {
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence": 1.0,
}


def _to_float(value: Any) -> float:
    text = str(value).strip()
    try:
        if text.endswith("%"):
            return float(text[:-1]) / 100.0
        return float(text)
    except ValueError:
        raise ValueError(f"'{text}' is not a valid number") from None


def parse_category_text(text: Any) -> Dict[str, float]:
    """Parse category proportions such as 'Staple:0.4,Drink:0.3' or a JSON object."""
    content = str(text).strip()
    if not content:
        raise ValueError("category specification must not be empty")
    if content.startswith("{"):
        data = json.loads(content)
        return {str(k).strip(): _to_float(v) for k, v in data.items()}
    result: Dict[str, float] = {}
    for part in re.split(r"[;|,]", content):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2:
            raise ValueError(f"category item '{part}' must look like Name:0.4")
        result[pieces[0].strip()] = _to_float(pieces[1])
    if not result:
        raise ValueError("no categories found")
    return result


def _normalise_header(column: Any) -> str:
    key = str(column).strip().lower().replace(" ", "_").replace("-", "_")
    return FIELD_ALIASES.get(key, key)


def _record_to_project(record: Dict[str, str], source: Path) -> Project:
    kwargs: Dict[str, Any] = {}
    for key in REQUIRED_TEXT_FIELDS:
        if not record.get(key):
            raise ValueError(f"missing value for '{key}'")
        kwargs[key] = record[key]
    for key in REQUIRED_NUMBER_FIELDS:
        if record.get(key, "") == "":
            raise ValueError(f"missing value for '{key}'")
        kwargs[key] = _to_float(record[key])
    for key, default in OPTIONAL_NUMBER_FIELDS.items():
        kwargs[key] = _to_float(record[key]) if record.get(key) else default

    categories: Dict[str, float] = {}
    if record.get("categories"):
        categories.update(parse_category_text(record["categories"]))
    for key, value in record.items():
        if key.startswith("category_") and value:
            categories[key[len("category_"):]] = _to_float(value)
    if not categories:
        raise ValueError("no category proportions found (use 'categories' or 'category_<name>' columns)")

    return Project(categories=categories, **kwargs)


def import_projects_from_csv(path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Import projects from CSV. Defaults to src/data/template.csv."""
    csv_path = Path(path) if path else TEMPLATE_CSV
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalise_header(column) for column in frame.columns]
    projects: List[Project] = []
    for line_no, (_, row) in enumerate(frame.iterrows(), start=2):
        record = {str(key): str(value).strip() for key, value in row.items()}
        if not record.get("name"):
            continue
        try:
            projects.append(_record_to_project(record, csv_path))
        except ValueError as exc:
            raise ValueError(f"{csv_path.name} line {line_no}: {exc}") from None
    return projects


def extract_key_metrics(project: Project) -> Dict[str, Any]:
    """Key metrics extracted from an imported project record."""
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
    }
