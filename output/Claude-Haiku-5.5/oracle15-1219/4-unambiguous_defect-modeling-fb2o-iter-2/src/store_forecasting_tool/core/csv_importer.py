"""Bulk CSV import of store projects, using src/data/template.csv as the template."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from ..config import TEMPLATE_PATH
from .project_models import Project, parse_category_text

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region", "region_name"),
    "business_circle_type": (
        "business_circle_type", "business_district_type", "business_district",
        "circle_type", "district_type",
    ),
    "longitude": ("longitude", "lon", "lng"),
    "latitude": ("latitude", "lat"),
    "categories": ("categories", "category_composition"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price",
                       "customer_unit_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_traffic"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio", "food_cost_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor", "labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "promotion_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
}

NUMERIC_FIELDS = (
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
)
REQUIRED_FIELDS = ("name", "avg_item_price")
CATEGORY_PREFIXES = ("category_", "cat_")


class ImportJob:
    """Result of a bulk import (ImportJob in the domain model)."""

    def __init__(self, sourceFile: str | Path, templatePath: str | Path):
        self.importId = uuid.uuid4().hex
        self.sourceFile = str(sourceFile)
        self.templatePath = str(templatePath)
        self.importedAt = datetime.now().isoformat(timespec="seconds")
        self.status = "pending"
        self.projects: list[Project] = []
        self.errors: list[str] = []
        self.warnings: list[str] = []


def _normalize_header(header: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _parse_number(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    text = str(value).strip().replace(",", "")
    if text == "" or text.lower() in ("nan", "none", "null", "-"):
        return default
    percent = text.endswith("%")
    if percent:
        text = text[:-1].strip()
    try:
        number = float(text)
    except ValueError as exc:
        raise ValueError(f"cannot parse number '{value}'") from exc
    return number / 100.0 if percent else number


def _template_warnings(template: Path, headers: list[str]) -> list[str]:
    if not template.exists():
        return []
    try:
        template_df = pd.read_csv(template, dtype=str, nrows=0)
    except Exception:  # noqa: BLE001 - template is advisory only
        return []
    expected = [_normalize_header(c) for c in template_df.columns]
    missing = [c for c in expected if c and c not in headers]
    if not missing:
        return []
    shown = ", ".join(missing[:20])
    suffix = " ..." if len(missing) > 20 else ""
    return [f"{len(missing)} template column(s) not found in source file, defaults used: {shown}{suffix}"]


def _row_to_project(row: dict[str, str]) -> Project:
    def pick(field_name: str) -> str:
        for alias in FIELD_ALIASES[field_name]:
            value = row.get(alias, "")
            if value is not None and str(value).strip() != "":
                return str(value).strip()
        return ""

    name = pick("name")
    if not name:
        raise ValueError("missing project name")
    if pick("avg_item_price") == "":
        raise ValueError("missing avg_item_price")

    numbers = {field_name: _parse_number(pick(field_name)) for field_name in NUMERIC_FIELDS}

    categories = parse_category_text(pick("categories"))
    for key, value in row.items():
        for prefix in CATEGORY_PREFIXES:
            if key.startswith(prefix) and len(key) > len(prefix):
                ratio = _parse_number(value, default=float("nan"))
                if ratio != ratio:
                    break
                if ratio > 1.0:
                    ratio = ratio / 100.0
                categories[key[len(prefix):]] = ratio
                break

    return Project(
        name=name,
        city=pick("city"),
        area=pick("area"),
        business_circle_type=pick("business_circle_type"),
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


def import_projects_from_csv(csv_path: str | Path, template_path: str | Path | None = None) -> ImportJob:
    """Import store projects from a CSV file and extract key metrics per row."""
    template = Path(template_path) if template_path else TEMPLATE_PATH
    source = Path(csv_path)
    job = ImportJob(source, template)

    if not source.exists():
        job.status = "failed"
        job.errors.append(f"source file not found: {source}")
        return job

    try:
        df = pd.read_csv(source, dtype=str, keep_default_na=False)
    except Exception as exc:  # noqa: BLE001
        job.status = "failed"
        job.errors.append(f"cannot read CSV file: {exc}")
        return job

    headers = [_normalize_header(c) for c in df.columns]
    job.warnings.extend(_template_warnings(template, headers))

    for line_no, record in enumerate(df.to_dict("records"), start=2):
        normalized = {
            _normalize_header(k): ("" if v is None else str(v)) for k, v in record.items()
        }
        if not any(v.strip() for v in normalized.values()):
            continue
        try:
            job.projects.append(_row_to_project(normalized))
        except (ValueError, KeyError, TypeError) as exc:
            job.errors.append(f"line {line_no}: {exc}")

    if job.projects and not job.errors:
        job.status = "completed"
    elif job.projects:
        job.status = "completed_with_errors"
    else:
        job.status = "failed"
    return job
