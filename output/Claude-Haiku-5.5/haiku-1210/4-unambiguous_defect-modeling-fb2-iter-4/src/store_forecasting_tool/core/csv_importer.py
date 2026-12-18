"""Bulk CSV import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from .project_models import BASE_PROJECT_FIELDS, Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"

TEXT_FIELDS = {"name", "city", "area", "business_circle_type"}
RATIO_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
}
OPTIONAL_NUMERIC_FIELDS = ("platform_subsidy_rate", "price_elasticity_coefficient", "category_influence_factor")

FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("project_name", "store_name", "store"),
    "city": ("city_name",),
    "area": ("region", "district"),
    "business_circle_type": ("business_district_type", "business_circle", "district_type"),
    "longitude": ("lng", "lon", "long"),
    "latitude": ("lat",),
    "avg_item_price": ("average_item_price", "unit_price", "avg_price"),
    "daily_customers": ("daily_passenger_flow", "daily_traffic", "exposure"),
    "conversion_rate": ("in_store_conversion_rate", "in_store_conversion"),
    "ingredient_cost_ratio": ("ingredient_ratio", "ingredient_cost"),
    "packaging_cost_ratio": ("packaging_ratio", "packaging_cost"),
    "monthly_rent": ("rent",),
    "monthly_labor_cost": ("labor_cost", "monthly_labor", "labour_cost"),
    "monthly_marketing_cost": ("marketing_cost", "promotion_cost"),
    "commission_rate": ("commission",),
    "platform_fee_rate": ("platform_fee",),
    "initial_investment": ("investment", "capex"),
    "platform_subsidy_rate": ("subsidy_rate",),
    "price_elasticity_coefficient": ("price_elasticity", "elasticity"),
    "category_influence_factor": ("category_influence",),
}


@dataclass
class CSVImportRecord:
    file_path: str
    imported_at: datetime
    template_path: str
    row_count: int


@dataclass
class ImportResult:
    projects: List[Project] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    metrics: List[Dict[str, Any]] = field(default_factory=list)
    record: Optional[CSVImportRecord] = None


def normalize_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _parse_number(text: str, field_name: str) -> float:
    raw = str(text).strip().replace(",", "")
    if raw.endswith("%"):
        return float(raw[:-1]) / 100.0
    value = float(raw)
    if field_name in RATIO_FIELDS and value > 1.0:
        value /= 100.0
    return value


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse ``"Name:0.5;Other:0.5"`` style category text into a dict."""
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", str(text or "")):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2:
            raise ValueError(f"category entry '{part}' must look like Name:ratio")
        ratio = float(pieces[1].strip().replace("%", ""))
        if ratio > 1.0:
            ratio /= 100.0
        result[pieces[0].strip()] = ratio
    return result


def _build_header_map(headers: List[str]) -> Tuple[Dict[str, str], Dict[str, str], List[str]]:
    mapping: Dict[str, str] = {}
    category_columns: Dict[str, str] = {}
    unmapped: List[str] = []
    for header in headers:
        if header is None:
            continue
        norm = normalize_header(header)
        if not norm:
            continue
        matched = None
        for canonical, aliases in FIELD_ALIASES.items():
            if norm == canonical or norm in aliases:
                matched = canonical
                break
        if matched is None:
            matched = next((c for c in BASE_PROJECT_FIELDS if c == norm), None)
        if matched is not None:
            if matched not in mapping:
                mapping[matched] = header
            continue
        if norm == "categories":
            mapping["categories"] = header
            continue
        cat_match = re.match(r"\s*category[_\s\-]+(.+)$", str(header), re.IGNORECASE)
        if cat_match:
            category_columns[cat_match.group(1).strip()] = header
            continue
        unmapped.append(header)
    return mapping, category_columns, unmapped


def _row_to_project(
    row: Dict[str, Any],
    mapping: Dict[str, str],
    category_columns: Dict[str, str],
    row_number: int,
) -> Project:
    values: Dict[str, Any] = {}
    errors: List[str] = []
    for name in BASE_PROJECT_FIELDS:
        header = mapping.get(name)
        raw = str(row.get(header) or "").strip() if header else ""
        if name in TEXT_FIELDS:
            values[name] = raw
            continue
        if raw == "":
            errors.append(f"missing value for {name}")
            values[name] = 0.0
            continue
        try:
            values[name] = _parse_number(raw, name)
        except ValueError:
            errors.append(f"invalid number for {name}: '{raw}'")
            values[name] = 0.0
    if errors:
        raise ValueError("; ".join(errors))
    if not values["name"]:
        values["name"] = f"store_{row_number}"

    categories: Dict[str, float] = {}
    if "categories" in mapping:
        categories.update(parse_category_text(row.get(mapping["categories"]) or ""))
    for cat_name, header in category_columns.items():
        raw = str(row.get(header) or "").strip()
        if raw:
            categories[cat_name] = _parse_number(raw, "category")
    if not categories:
        raise ValueError("no category proportions found")

    project = Project(categories=categories, **values)
    for name in OPTIONAL_NUMERIC_FIELDS:
        header = mapping.get(name)
        raw = str(row.get(header) or "").strip() if header else ""
        if raw:
            setattr(project, name, _parse_number(raw, name))
    return project


def extract_key_metrics(project: Project) -> Dict[str, Any]:
    """Extract the key metrics that are summarised after import."""
    return {
        "name": project.name,
        "city": project.city,
        "avg_item_price": project.avg_item_price,
        "daily_customers": project.daily_customers,
        "conversion_rate": project.conversion_rate,
        "monthly_fixed_cost": project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
        "category_count": len(project.categories),
    }


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> ImportResult:
    """Import projects from a CSV file (defaults to the bundled template path)."""
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    result = ImportResult()
    with open(path, "r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        headers = [h for h in (reader.fieldnames or []) if h is not None]
        mapping, category_columns, unmapped = _build_header_map(headers)
        if unmapped:
            result.warnings.append("Ignored columns: " + ", ".join(unmapped))
        for name in BASE_PROJECT_FIELDS:
            if name not in mapping:
                result.warnings.append(f"Column for '{name}' not found in CSV.")
        row_count = 0
        for row_number, row in enumerate(reader, start=2):
            if not any(str(v or "").strip() for v in row.values()):
                continue
            row_count += 1
            try:
                project = _row_to_project(row, mapping, category_columns, row_number)
            except ValueError as exc:
                result.warnings.append(f"Row {row_number} skipped: {exc}")
                continue
            result.projects.append(project)
            result.metrics.append(extract_key_metrics(project))
    result.record = CSVImportRecord(
        file_path=str(path),
        imported_at=datetime.now(),
        template_path=str(TEMPLATE_PATH),
        row_count=row_count,
    )
    return result
