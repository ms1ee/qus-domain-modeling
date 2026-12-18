"""Bulk CSV import of store projects using src/data/template.csv as the reference template."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from .project_models import TEMPLATE_CSV_PATH, Project
from .validation import has_errors

HEADER_ALIASES: Dict[str, List[str]] = {
    "name": ["store_name", "store", "shop_name", "project_name"],
    "city": ["city_name"],
    "area": ["region", "district", "area_name"],
    "business_circle_type": [
        "business_district_type",
        "business_circle",
        "business_district",
        "circle_type",
        "business_type",
    ],
    "longitude": ["lng", "lon", "long"],
    "latitude": ["lat"],
    "categories": ["category_composition", "category_proportions", "category_mix"],
    "avg_item_price": ["average_item_price", "unit_price", "avg_price", "customer_unit_price"],
    "daily_customers": ["daily_passenger_flow", "daily_traffic", "passenger_flow", "daily_passersby"],
    "conversion_rate": ["order_conversion_rate", "order_conversion"],
    "ingredient_cost_ratio": ["food_cost_ratio", "ingredient_ratio", "ingredient_cost"],
    "packaging_cost_ratio": ["packaging_ratio", "packaging_cost"],
    "monthly_rent": ["rent", "rent_monthly"],
    "monthly_labor_cost": ["labor_cost", "monthly_labor", "salary", "monthly_salary"],
    "monthly_marketing_cost": ["marketing_cost", "promotion_cost", "monthly_promotion_cost"],
    "commission_rate": ["commission"],
    "platform_fee_rate": ["platform_fee"],
    "initial_investment": ["investment", "capex", "upfront_investment"],
}

TEXT_FIELDS = {"name", "city", "area", "business_circle_type"}
RATE_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}
NUMERIC_FIELDS = {
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
} | RATE_FIELDS


def _normalize_header(header: Optional[str]) -> str:
    text = re.sub(r"\(.*?\)|（.*?）", "", header or "")
    text = text.strip().lower()
    text = re.sub(r"[\s\-/]+", "_", text)
    return text.strip("_")


def _build_column_map(headers: List[str]) -> Dict[str, str]:
    normalized = {}
    for header in headers:
        key = _normalize_header(header)
        if key and key not in normalized:
            normalized[key] = header
    mapping: Dict[str, str] = {}
    for field_name, aliases in HEADER_ALIASES.items():
        for alias in [field_name] + aliases:
            if alias in normalized:
                mapping[field_name] = normalized[alias]
                break
    return mapping


def _parse_number(text: Any, field_name: str) -> Optional[float]:
    raw = str(text).strip().replace(",", "")
    if raw == "":
        return None
    is_percent = raw.endswith("%")
    if is_percent:
        raw = raw[:-1].strip()
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"'{field_name}' must be numeric, got {text!r}") from exc
    if is_percent:
        return value / 100.0
    if field_name in RATE_FIELDS and value > 1.0:
        return value / 100.0
    return value


def _normalize_category_values(values: Dict[str, float]) -> Dict[str, float]:
    """Convert percentage-style values (sum > 1.5) to fractions."""
    if not values:
        return values
    total = sum(values.values())
    if total > 1.5 and all(v <= 100 for v in values.values()):
        return {k: v / 100.0 for k, v in values.items()}
    return values


def parse_categories(text: Any) -> Dict[str, float]:
    """Parse category composition text such as ``Main:0.5;Drink:0.3`` or a JSON object."""
    raw = str(text or "").strip()
    if not raw:
        return {}
    if raw.startswith("{"):
        data = json.loads(raw)
        return _normalize_category_values({str(k): float(v) for k, v in data.items()})
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", raw):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2:
            raise ValueError(f"invalid category entry {part!r}; expected 'name:ratio'")
        value = _parse_number(pieces[1], "categories")
        if value is None:
            raise ValueError(f"missing ratio for category {pieces[0].strip()!r}")
        result[pieces[0].strip()] = value
    return _normalize_category_values(result)


def _category_columns(headers: List[str], mapping: Dict[str, str]) -> Dict[str, str]:
    """Find columns of the form 'category_<name>' holding per-category proportions."""
    used = set(mapping.values())
    result: Dict[str, str] = {}
    for header in headers:
        if not header or header in used:
            continue
        normalized = _normalize_header(header)
        if normalized.startswith("category_") and normalized != "category_composition":
            name = re.sub(r"^\s*category[\s_\-:]*", "", header, flags=re.IGNORECASE).strip()
            if name:
                result[name] = header
    return result


def _row_to_project(
    row: Dict[str, Any],
    mapping: Dict[str, str],
    category_columns: Dict[str, str],
) -> Project:
    kwargs: Dict[str, Any] = {}
    categories: Dict[str, float] = {}

    for field_name, header in mapping.items():
        raw = row.get(header)
        if raw is None or str(raw).strip() == "":
            continue
        if field_name in TEXT_FIELDS:
            kwargs[field_name] = str(raw).strip()
        elif field_name == "categories":
            categories.update(parse_categories(raw))
        elif field_name in NUMERIC_FIELDS:
            kwargs[field_name] = _parse_number(raw, field_name)

    for cat_name, header in category_columns.items():
        raw = row.get(header)
        if raw is None or str(raw).strip() == "":
            continue
        value = _parse_number(raw, "categories")
        if value is not None:
            categories[cat_name] = value

    kwargs["categories"] = _normalize_category_values(categories)
    if not str(kwargs.get("name", "")).strip():
        raise ValueError("store name is missing")
    return Project(**kwargs)


def import_projects_from_csv(
    csv_path: Optional[Union[str, Path]] = None,
) -> Tuple[List[Project], List[str]]:
    """Import projects from a CSV file.

    Returns a tuple ``(projects, messages)`` where messages describe skipped rows
    and validation findings for imported rows. Defaults to src/data/template.csv.
    """
    path = Path(csv_path) if csv_path is not None else TEMPLATE_CSV_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    projects: List[Project] = []
    messages: List[str] = []

    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        sample = fh.read(4096)
        fh.seek(0)
        delimiter = ","
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
        except csv.Error:
            delimiter = ","
        reader = csv.DictReader(fh, delimiter=delimiter)
        headers = [h for h in (reader.fieldnames or []) if h is not None]
        mapping = _build_column_map(headers)
        if "name" not in mapping:
            raise ValueError("CSV is missing the required store name column")
        category_columns = _category_columns(headers, mapping)

        for line_no, row in enumerate(reader, start=2):
            try:
                project = _row_to_project(row, mapping, category_columns)
            except (ValueError, json.JSONDecodeError) as exc:
                messages.append(f"Row {line_no}: skipped ({exc})")
                continue
            projects.append(project)
            for msg in project.validate():
                if msg.startswith("INFO"):
                    continue
                messages.append(f"Row {line_no} [{project.name}]: {msg}")
            if has_errors(project.validate()):
                messages.append(f"Row {line_no} [{project.name}]: imported with errors, please review")

    messages.insert(0, f"Imported {len(projects)} project(s) from {path.name}")
    return projects, messages
