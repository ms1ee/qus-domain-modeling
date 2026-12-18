"""Bulk CSV import of store projects, using src/data/template.csv as the reference layout."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import NUMERIC_FIELDS, RATIO_FIELDS, TEMPLATE_PATH, Project, validate_project

FIELD_ALIASES = {
    "store_name": "name",
    "store": "name",
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "circle_type": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "long": "longitude",
    "lat": "latitude",
    "avg_price": "avg_item_price",
    "average_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "unit_price": "avg_item_price",
    "daily_customer": "daily_customers",
    "daily_traffic": "daily_customers",
    "passenger_flow": "daily_customers",
    "conversion": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "labour_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
    "initial_cost": "initial_investment",
    "subsidy_rate": "platform_subsidy_rate",
    "elasticity": "price_elasticity",
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
REQUIRED_NUMERIC = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "monthly_rent",
    "monthly_labor_cost",
)
OPTIONAL_DEFAULTS = {
    "longitude": 0.0,
    "latitude": 0.0,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.04,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}
CATEGORY_PREFIXES = ("category_", "cat_")
CATEGORY_SUFFIXES = ("_ratio", "_pct", "_share", "_percent")


def _normalize_column(column: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(column).strip().lower()).strip("_")


def _canonical_record(raw_row: dict) -> dict[str, str]:
    record: dict[str, str] = {}
    for key, value in raw_row.items():
        if key is None:
            continue
        canonical = FIELD_ALIASES.get(key, key)
        text = "" if value is None else str(value).strip()
        if canonical not in record or (not record[canonical] and text):
            record[canonical] = text
    return record


def _parse_number(text: str) -> float:
    cleaned = text.replace(",", "").replace("\u00a5", "").replace("\uffe5", "").strip()
    is_percent = cleaned.endswith("%")
    cleaned = cleaned.rstrip("%").strip()
    value = float(cleaned)
    return value / 100.0 if is_percent else value


def _parse_categories(record: dict[str, str]) -> dict[str, float]:
    categories: dict[str, float] = {}
    raw = record.get("categories", "")
    if raw:
        if raw.lstrip().startswith("{"):
            for name, value in json.loads(raw).items():
                categories[str(name).strip()] = _parse_number(str(value))
        else:
            for part in re.split(r"[;|]", raw):
                if not part.strip():
                    continue
                if ":" not in part:
                    raise ValueError(f"bad category item {part.strip()!r}; expected name:share")
                name, value = part.rsplit(":", 1)
                categories[name.strip()] = _parse_number(value)

    for key, value in record.items():
        for prefix in CATEGORY_PREFIXES:
            if key.startswith(prefix) and value:
                name = key[len(prefix):]
                for suffix in CATEGORY_SUFFIXES:
                    if name.endswith(suffix):
                        name = name[: -len(suffix)]
                        break
                categories[name.replace("_", " ").strip().title()] = _parse_number(value)
                break

    if not categories:
        raise ValueError("no category composition found")
    total = sum(categories.values())
    if total > 1.5:
        categories = {k: v / 100.0 for k, v in categories.items()}
        total = sum(categories.values())
    if total <= 0:
        raise ValueError("category shares must be positive")
    if abs(total - 1.0) > 1e-6:
        categories = {k: v / total for k, v in categories.items()}
    return categories


def _row_to_project(record: dict[str, str], row_no: int) -> Project:
    kwargs: dict[str, Any] = {
        "name": record.get("name") or f"store_row_{row_no}",
        "city": record.get("city") or "Unknown",
        "area": record.get("area") or "Unknown",
        "business_circle_type": record.get("business_circle_type") or "Unknown",
    }
    for field_name in NUMERIC_FIELDS:
        raw = record.get(field_name, "")
        if not raw:
            if field_name in REQUIRED_NUMERIC:
                raise ValueError(f"missing required value '{field_name}'")
            kwargs[field_name] = OPTIONAL_DEFAULTS[field_name]
            continue
        try:
            value = _parse_number(raw)
        except ValueError as exc:
            raise ValueError(f"'{field_name}' is not numeric: {raw!r}") from exc
        if field_name in RATIO_FIELDS and "%" not in raw and value > 1:
            value /= 100.0
        kwargs[field_name] = value
    kwargs["categories"] = _parse_categories(record)
    return Project(**kwargs)


def import_projects_from_csv(path: str | Path = TEMPLATE_PATH) -> tuple[list[Project], list[str]]:
    """Import projects from a CSV file. Returns (valid projects, messages about skipped rows and warnings)."""
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    frame = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_column(c) for c in frame.columns]

    projects: list[Project] = []
    messages: list[str] = []
    for row_no, raw_row in enumerate(frame.to_dict(orient="records"), start=2):
        record = _canonical_record(raw_row)
        try:
            project = _row_to_project(record, row_no)
        except (ValueError, KeyError, TypeError) as exc:
            messages.append(f"Row {row_no}: skipped - {exc}")
            continue
        errors, warnings = validate_project(project)
        if errors:
            messages.append(f"Row {row_no}: skipped - {'; '.join(errors)}")
            continue
        for warning in warnings:
            messages.append(f"Row {row_no} ({project.name}) warning: {warning}")
        projects.append(project)
    return projects, messages


def extract_key_metrics(project: Project) -> dict[str, Any]:
    """Key metrics extracted from an imported project for quick review."""
    total_share = sum(project.categories.values()) or 1.0
    dominant = max(project.categories.items(), key=lambda item: item[1])[0]
    return {
        "store": project.name,
        "city": project.city,
        "region": project.area,
        "business_district_type": project.business_circle_type,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "variable_cost_ratio": (
            project.ingredient_cost_ratio
            + project.packaging_cost_ratio
            + project.commission_rate
            + project.platform_fee_rate
        ),
        "fixed_monthly_cost": project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
        "category_count": len(project.categories),
        "dominant_category": dominant,
        "dominant_share": project.categories[dominant] / total_share,
    }
