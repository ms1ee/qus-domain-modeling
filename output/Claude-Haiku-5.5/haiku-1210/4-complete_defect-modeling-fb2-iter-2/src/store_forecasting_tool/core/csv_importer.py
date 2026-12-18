"""Bulk CSV import of store projects using src/data/template.csv as the template."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Union

import pandas as pd

from .project_models import Project

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "data" / "template.csv"
CATEGORY_PREFIX = "category_"

FIELD_ALIASES: Dict[str, List[str]] = {
    "name": ["name", "store_name", "store", "shop_name"],
    "city": ["city"],
    "area": ["area", "region", "district"],
    "business_circle_type": [
        "business_circle_type",
        "business_district_type",
        "circle_type",
        "business_type",
    ],
    "longitude": ["longitude", "lng", "lon"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_price", "unit_price", "avg_price"],
    "daily_customers": ["daily_customers", "daily_customer", "daily_traffic"],
    "conversion_rate": ["conversion_rate", "order_conversion_rate"],
    "ingredient_cost_ratio": ["ingredient_cost_ratio", "ingredient_ratio"],
    "packaging_cost_ratio": ["packaging_cost_ratio", "packaging_ratio"],
    "monthly_rent": ["monthly_rent", "rent"],
    "monthly_labor_cost": ["monthly_labor_cost", "labor_cost", "labor"],
    "monthly_marketing_cost": ["monthly_marketing_cost", "marketing_cost", "promotion_cost"],
    "commission_rate": ["commission_rate", "commission"],
    "platform_fee_rate": ["platform_fee_rate", "platform_fee"],
    "initial_investment": ["initial_investment", "investment"],
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
NUMERIC_FIELDS = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


@dataclass
class CSVImport:
    import_id: str
    file_path: str
    imported_at: datetime
    extracted_record_count: int


@dataclass
class ImportTemplate:
    template_path: str
    column_definitions: str
    example_data: str


def _normalize_column(column: object) -> str:
    return re.sub(r"[\s\-]+", "_", str(column).strip().lower())


def _read_csv(path: Union[str, Path]) -> pd.DataFrame:
    last_error: Exception = ValueError("Unable to decode CSV file")
    for encoding in ("utf-8-sig", "gbk", "utf-8"):
        try:
            return pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
    raise ValueError(f"Unable to read CSV file {path}: {last_error}")


def _parse_number(text: str, column: str, row_no: int) -> float:
    cleaned = str(text).strip().replace(",", "")
    if cleaned == "":
        return 0.0
    is_percent = cleaned.endswith("%")
    cleaned = cleaned.rstrip("%")
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"Row {row_no}: column '{column}' has non-numeric value '{text}'") from exc
    return value / 100.0 if is_percent else value


def _parse_ratio(text: str, column: str, row_no: int) -> float:
    value = _parse_number(text, column, row_no)
    if value > 1.0:
        value /= 100.0
    return value


def import_projects_from_csv(path: Union[str, Path]) -> Tuple[List[Project], CSVImport]:
    """Import projects from a CSV file and extract key metrics for each record."""
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"CSV file not found: {source}")

    frame = _read_csv(source)
    frame.columns = [_normalize_column(c) for c in frame.columns]

    column_map: Dict[str, str] = {}
    for field, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in frame.columns:
                column_map[field] = alias
                break

    category_columns = [c for c in frame.columns if c.startswith(CATEGORY_PREFIX)]
    categories_column = "categories" if "categories" in frame.columns else None

    projects: List[Project] = []
    for index, row in frame.iterrows():
        row_no = int(index) + 2  # header is line 1
        raw = {field: str(row[col]).strip() for field, col in column_map.items()}
        category_raw = {c: str(row[c]).strip() for c in category_columns}
        json_raw = str(row[categories_column]).strip() if categories_column else ""
        if all(v == "" for v in raw.values()) and all(v == "" for v in category_raw.values()) and json_raw == "":
            continue

        kwargs: Dict[str, object] = {}
        for field in TEXT_FIELDS:
            if field in raw:
                kwargs[field] = raw[field]
        for field in NUMERIC_FIELDS:
            if field in raw:
                kwargs[field] = _parse_number(raw[field], field, row_no)
        for field in RATIO_FIELDS:
            if field in raw:
                kwargs[field] = _parse_ratio(raw[field], field, row_no)

        categories: Dict[str, float] = {}
        for column, text in category_raw.items():
            if text == "":
                continue
            value = _parse_ratio(text, column, row_no)
            if value > 0:
                categories[column[len(CATEGORY_PREFIX):]] = value
        if json_raw:
            try:
                parsed = json.loads(json_raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Row {row_no}: 'categories' is not valid JSON") from exc
            categories.update({str(k): float(v) for k, v in parsed.items()})
        kwargs["categories"] = categories

        name = str(kwargs.pop("name", "")) or f"store_row_{row_no}"
        projects.append(Project(name=name, **kwargs))

    record = CSVImport(
        import_id=uuid.uuid4().hex,
        file_path=str(source),
        imported_at=datetime.now(),
        extracted_record_count=len(projects),
    )
    return projects, record


def get_import_template() -> ImportTemplate:
    """Return the import template path with its column definitions and example rows."""
    if not TEMPLATE_PATH.exists():
        return ImportTemplate(str(TEMPLATE_PATH), "", "")
    lines = TEMPLATE_PATH.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    header = lines[0] if lines else ""
    examples = "\n".join(lines[1:])
    return ImportTemplate(str(TEMPLATE_PATH), header, examples)
