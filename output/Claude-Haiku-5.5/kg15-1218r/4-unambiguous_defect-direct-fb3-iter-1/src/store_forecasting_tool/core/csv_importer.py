"""Bulk CSV import of projects using src/data/template.csv as the reference template."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .project_io import TEMPLATE_PATH
from .project_models import Project

FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "project_name", "store_name", "store"],
    "city": ["city"],
    "area": ["area", "region"],
    "business_circle_type": ["business_circle_type", "business_circle", "business_district_type",
                             "district_type", "circle_type"],
    "longitude": ["longitude", "lng", "lon"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_item_price", "avg_price", "unit_price",
                       "customer_unit_price"],
    "daily_customers": ["daily_customers", "daily_passenger_flow", "daily_traffic", "passenger_flow"],
    "conversion_rate": ["conversion_rate", "in_store_conversion_rate", "instore_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio", "ingredient_cost"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio", "packaging_cost"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "marketing"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment"],
    "platform_subsidy_rate": ["platform_subsidy_rate", "subsidy_rate"],
    "price_elasticity": ["price_elasticity", "elasticity"],
    "category_influence_factor": ["category_influence_factor", "category_factor"],
}

STRING_FIELDS = {"name", "city", "area", "business_circle_type"}
RATIO_FIELDS = {
    "conversion_rate", "ingredient_cost_ratio", "packaging_cost_ratio",
    "commission_rate", "platform_fee_rate", "platform_subsidy_rate",
}
DEFAULTS: Dict[str, float] = {
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}
CATEGORY_PREFIXES = ("category_", "cat_")
RESERVED_HEADERS = {"categories", "category", "category_influence_factor", "category_factor"}


def _normalize_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", header.strip().lower()).strip("_")


def _first_value(record: Dict[str, str], aliases: List[str]) -> Optional[str]:
    for alias in aliases:
        if alias in record and str(record[alias]).strip() != "":
            return record[alias]
    return None


def _parse_number(raw: Optional[str], is_ratio: bool) -> Optional[float]:
    if raw is None:
        return None
    text = str(raw).strip()
    if text == "":
        return None
    has_percent = "%" in text
    value = float(text.replace("%", "").replace(",", "").strip())
    if has_percent:
        value /= 100.0
    elif is_ratio and value > 1:
        value /= 100.0
    return value


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse category composition text.

    Accepts either a JSON object (``{"Rice": 0.4}``) or pairs such as
    ``Rice:0.4;Noodles:0.3;Drinks:0.3`` (separators ``;``, ``|`` or ``,``).
    Percentages (``40%``) and values above 1 are converted to ratios.
    """
    text = (text or "").strip()
    if not text:
        return {}
    if text.startswith("{"):
        raw = json.loads(text)
        items = list(raw.items())
    else:
        items = []
        for part in re.split(r"[;|,]", text):
            part = part.strip()
            if not part:
                continue
            if ":" in part:
                key, value = part.rsplit(":", 1)
            elif "=" in part:
                key, value = part.rsplit("=", 1)
            else:
                raise ValueError(f"Cannot parse category entry '{part}'; use Name:ratio.")
            items.append((key.strip(), value.strip()))

    result: Dict[str, float] = {}
    for key, value in items:
        name = str(key).strip()
        if not name:
            continue
        text_value = str(value).strip()
        ratio = float(text_value.replace("%", "").strip())
        if "%" in text_value or ratio > 1:
            ratio /= 100.0
        result[name] = ratio
    return result


def _collect_categories(record: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for header in ("categories", "category"):
        if header in record and record[header].strip():
            categories.update(parse_category_text(record[header]))
    for header, raw in record.items():
        if header in RESERVED_HEADERS:
            continue
        for prefix in CATEGORY_PREFIXES:
            if header.startswith(prefix) and str(raw).strip():
                cat_name = header[len(prefix):].replace("_", " ").strip().title()
                value = float(str(raw).strip().replace("%", "").replace(",", ""))
                if "%" in str(raw) or value > 1:
                    value /= 100.0
                if cat_name:
                    categories[cat_name] = value
                break
    return categories


def _record_to_project(record: Dict[str, str], row_no: int) -> Project:
    kwargs: Dict[str, Any] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        raw = _first_value(record, aliases)
        if field_name in STRING_FIELDS:
            kwargs[field_name] = "" if raw is None else str(raw).strip()
        else:
            number = _parse_number(raw, field_name in RATIO_FIELDS)
            kwargs[field_name] = number if number is not None else DEFAULTS.get(field_name, 0.0)
    if not kwargs["name"]:
        kwargs["name"] = f"imported_row_{row_no}"
    kwargs["categories"] = _collect_categories(record)
    return Project(**kwargs)


def import_projects_from_csv(path: Path | str = TEMPLATE_PATH) -> List[Project]:
    """Import projects from a CSV file.

    Columns are matched by normalised header names (case-insensitive, spaces
    and hyphens become underscores) and common aliases. Category composition
    is read from ``category_<name>`` / ``cat_<name>`` columns or from a
    ``categories`` column. Key metrics are extracted into Project objects.
    """
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        return []

    headers = [_normalize_header(h) for h in rows[0]]
    projects: List[Project] = []
    for row_no, raw_row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in raw_row):
            continue
        record = {headers[i]: raw_row[i] for i in range(min(len(headers), len(raw_row)))}
        try:
            projects.append(_record_to_project(record, row_no))
        except ValueError as exc:
            raise ValueError(f"CSV row {row_no}: {exc}") from exc
    return projects
