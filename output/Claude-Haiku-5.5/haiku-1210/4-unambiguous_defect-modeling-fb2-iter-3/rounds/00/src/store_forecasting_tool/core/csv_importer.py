"""Bulk import of store projects from CSV files using data/template.csv as the template."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from ..analysis.cost_analyzer import analyze_costs_and_profits
from ..analysis.prediction_engine import predict_daily_orders
from .project_models import NUMERIC_FIELDS, TEXT_FIELDS, Project
from .validation import validate_project

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
TEMPLATE_PATH = DATA_DIR / "template.csv"

RATE_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
}

FIELD_ALIASES: Dict[str, tuple] = {
    "name": ("name", "project_name", "store_name", "store"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": ("business_circle_type", "business_district_type", "circle_type"),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "categories": ("categories", "category_mix", "category_composition"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price"),
    "daily_customers": ("daily_customers", "daily_customer_flow", "daily_passengers"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost"),
    "commission_rate": ("commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "platform_fee"),
    "initial_investment": ("initial_investment", "investment"),
    "platform_subsidy_rate": ("platform_subsidy_rate", "subsidy_rate"),
    "price_elasticity_coefficient": ("price_elasticity_coefficient", "price_elasticity"),
    "category_influence_factor": ("category_influence_factor", "influence_factor"),
}


@dataclass
class ImportResult:
    """Outcome of a CSV import (domain: CsvImport)."""

    import_id: str
    source_file_path: str
    template_path: str
    imported_at: datetime
    projects: List[Project] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    key_metrics: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def record_count(self) -> int:
        return len(self.projects)


def normalize_header(header: str) -> str:
    """Normalize a CSV column name to snake_case lower case."""
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def parse_number(text: Any, field_name: str) -> float:
    """Parse a numeric cell; supports thousands separators and trailing '%'."""
    cleaned = str(text).strip().replace(",", "")
    is_percent = cleaned.endswith("%")
    if is_percent:
        cleaned = cleaned[:-1].strip()
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"'{field_name}' value '{text}' is not a number") from exc
    return value / 100.0 if is_percent else value


def parse_categories(text: Any) -> Dict[str, float]:
    """Parse category proportions from 'A:0.5|B:0.5' or JSON object text."""
    raw = str(text).strip()
    pairs: List[tuple] = []
    if raw.startswith("{"):
        pairs = list(json.loads(raw).items())
    else:
        for part in re.split(r"[|;]", raw):
            part = part.strip()
            if not part:
                continue
            separator = ":" if ":" in part else "="
            if separator not in part:
                raise ValueError(f"category '{part}' must be written as name:ratio")
            name, value = part.rsplit(separator, 1)
            pairs.append((name.strip(), value.strip()))
    result: Dict[str, float] = {}
    for name, value in pairs:
        if not str(name).strip():
            raise ValueError("category name must not be empty")
        result[str(name).strip()] = parse_number(str(value), "categories")
    if result and any(value > 1 for value in result.values()):
        result = {key: value / 100.0 for key, value in result.items()}
    return result


def _pick(values: Dict[str, Any], field_name: str) -> Optional[str]:
    for alias in FIELD_ALIASES.get(field_name, (field_name,)):
        if alias in values and str(values[alias]).strip() != "":
            return str(values[alias])
    return None


def _categories_from_columns(values: Dict[str, Any]) -> Dict[str, float]:
    known = {"category_influence_factor"}
    result: Dict[str, float] = {}
    for key, value in values.items():
        if key.startswith("category_") and key not in known and str(value).strip():
            name = key[len("category_"):]
            result[name] = parse_number(value, key)
    if result and any(value > 1 for value in result.values()):
        result = {key: value / 100.0 for key, value in result.items()}
    return result


def _row_to_project(values: Dict[str, Any]) -> Project:
    kwargs: Dict[str, Any] = {}
    for field_name in TEXT_FIELDS:
        raw = _pick(values, field_name)
        if raw is None:
            raise ValueError(f"missing value for '{field_name}'")
        kwargs[field_name] = raw.strip()
    for field_name in NUMERIC_FIELDS:
        raw = _pick(values, field_name)
        if raw is None:
            raise ValueError(f"missing value for '{field_name}'")
        number = parse_number(raw, field_name)
        if field_name in RATE_FIELDS and number > 1:
            number = number / 100.0
        kwargs[field_name] = number
    category_raw = _pick(values, "categories")
    categories = parse_categories(category_raw) if category_raw else _categories_from_columns(values)
    if not categories:
        raise ValueError("no category proportions found")
    kwargs["categories"] = categories

    project = Project(**kwargs)
    subsidy = _pick(values, "platform_subsidy_rate")
    if subsidy is not None:
        project.platform_subsidy_rate = parse_number(subsidy, "platform_subsidy_rate")
    elasticity = _pick(values, "price_elasticity_coefficient")
    if elasticity is not None:
        project.price_elasticity_coefficient = parse_number(elasticity, "price_elasticity_coefficient")
    influence = _pick(values, "category_influence_factor")
    if influence is not None:
        project.category_influence_factor = parse_number(influence, "category_influence_factor")
    return project


def extract_key_metrics(project: Project) -> Dict[str, Any]:
    """Extract key performance metrics for one project."""
    prediction = predict_daily_orders(project)
    analysis = analyze_costs_and_profits(project, prediction)
    return {
        "name": project.name,
        "predicted_daily_orders": analysis["predicted_daily_orders"],
        "customer_unit_price": analysis["customer_unit_price"],
        "gross_profit_margin": analysis["gross_profit_margin"],
        "net_profit": analysis["net_profit"],
        "payback_period_months": analysis["payback_period_months"],
    }


def import_projects_from_csv(csv_path: Path, template_path: Path = TEMPLATE_PATH) -> ImportResult:
    """Import projects from a CSV file. Rows with errors are skipped and reported."""
    source = Path(csv_path)
    if not source.exists():
        raise FileNotFoundError(f"CSV file not found: {source}")

    result = ImportResult(
        import_id=uuid.uuid4().hex,
        source_file_path=str(source),
        template_path=str(template_path),
        imported_at=datetime.now(),
    )

    frame = pd.read_csv(source, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [normalize_header(column) for column in frame.columns]

    for index, row in frame.iterrows():
        line_number = int(index) + 2
        values = {str(key): value for key, value in row.to_dict().items()}
        try:
            project = _row_to_project(values)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            result.errors.append(f"Row {line_number}: {exc}")
            continue
        row_errors, row_warnings = validate_project(project)
        result.errors.extend(f"Row {line_number}: {message}" for message in row_errors)
        result.warnings.extend(f"Row {line_number}: {message}" for message in row_warnings)
        if row_errors:
            continue
        result.projects.append(project)
        result.key_metrics.append(extract_key_metrics(project))

    return result
