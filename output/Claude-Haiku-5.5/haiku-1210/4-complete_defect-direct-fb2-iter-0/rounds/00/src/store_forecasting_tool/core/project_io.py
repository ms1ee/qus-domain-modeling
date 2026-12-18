"""Project persistence (JSON files) and bulk CSV import."""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Union

import pandas as pd

from .project_models import PROJECTS_DIR, RATIO_FIELDS, TEMPLATE_CSV_PATH, Project

_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
_NUMERIC_FIELDS = (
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
_REQUIRED_POSITIVE = ("avg_item_price", "daily_customers")

# Alternative column names accepted in the CSV import (after header normalisation).
CSV_ALIASES: Dict[str, tuple] = {
    "name": ("project_name", "store_name", "store", "project", "shop_name"),
    "city": ("city_name",),
    "area": ("region", "district", "area_name", "county"),
    "business_circle_type": ("business_district_type", "business_type", "circle_type",
                             "business_circle", "district_type"),
    "longitude": ("lng", "lon", "long"),
    "latitude": ("lat",),
    "avg_item_price": ("average_item_price", "avg_price", "average_price", "unit_price",
                       "customer_unit_price", "avg_unit_price"),
    "daily_customers": ("daily_customer_flow", "daily_traffic", "exposure",
                        "daily_passenger_flow", "daily_visitors"),
    "conversion_rate": ("order_conversion_rate", "order_rate", "conversion"),
    "ingredient_cost_ratio": ("ingredient_ratio", "food_cost_ratio", "ingredient_cost_pct"),
    "packaging_cost_ratio": ("packaging_ratio", "packaging_cost_pct"),
    "monthly_rent": ("rent", "rent_monthly", "monthly_rent_cost"),
    "monthly_labor_cost": ("labor_cost", "monthly_labor", "labor", "personnel_cost", "monthly_salary"),
    "monthly_marketing_cost": ("marketing_cost", "marketing", "promotion_cost", "monthly_promotion_cost"),
    "commission_rate": ("commission", "commission_pct"),
    "platform_fee_rate": ("platform_fee", "platform_fee_pct", "payment_fee_rate"),
    "initial_investment": ("investment", "initial_cost", "capex", "total_investment"),
}

_CAT_PREFIXES = ("category_", "cat_")
_CAT_SUFFIXES = ("_ratio", "_proportion", "_pct", "_percent", "_share", "_rate")

_FILENAME_BAD_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


# ---------------------------------------------------------------- JSON storage

def _safe_filename(name: str) -> str:
    return _FILENAME_BAD_CHARS.sub("_", str(name).strip()) or "project"


def project_file_path(name: str) -> Path:
    """Return the JSON file path used for a project with the given name."""
    return PROJECTS_DIR / f"{_safe_filename(name)}.json"


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON (default: src/data/projects/<name>.json)."""
    target = Path(path) if path else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name stored in src/data/projects/."""
    text = str(name_or_path)
    raw = Path(text)
    stem = raw.stem if raw.suffix.lower() == ".json" else text
    candidates = [raw, PROJECTS_DIR / raw.name, project_file_path(stem)]
    for candidate in candidates:
        if candidate.is_file():
            data = json.loads(candidate.read_text(encoding="utf-8"))
            return Project.from_dict(data)
    raise FileNotFoundError(f"No project file found for '{text}'.")


def list_projects() -> List[str]:
    """List names of stored projects (JSON file stems)."""
    if not PROJECTS_DIR.is_dir():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))


# ---------------------------------------------------------------- CSV import

def _normalize_header(header: Any) -> str:
    text = str(header).strip().lower()
    return re.sub(r"[\s\-/]+", "_", text)


def _parse_number(raw: Any) -> Optional[float]:
    """Parse a number from a CSV cell. Accepts '%' suffixes and thousands separators."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        value = float(raw)
        return None if math.isnan(value) else value
    text = str(raw).strip()
    if not text:
        return None
    is_percent = text.endswith("%")
    text = text.rstrip("%").replace(",", "").strip()
    try:
        value = float(text)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return value / 100.0 if is_percent else value


def _ratio(value: float) -> float:
    """Convert a percentage-style value (e.g. 32 meaning 32%) to a fraction."""
    if 1.0 < value <= 100.0:
        return value / 100.0
    return value


def _column_map(columns: List[str]) -> Dict[str, str]:
    normalized = {_normalize_header(c): c for c in columns}
    mapping: Dict[str, str] = {}
    for field_name in (*_TEXT_FIELDS, *_NUMERIC_FIELDS):
        for candidate in (field_name, *CSV_ALIASES.get(field_name, ())):
            if candidate in normalized:
                mapping[field_name] = normalized[candidate]
                break
    return mapping


def _category_columns(columns: List[str]) -> Dict[str, str]:
    """Detect category proportion columns such as 'category_main_ratio'."""
    result: Dict[str, str] = {}
    for col in columns:
        norm = _normalize_header(col)
        for prefix in _CAT_PREFIXES:
            if norm.startswith(prefix) and len(norm) > len(prefix):
                name = norm[len(prefix):]
                for suffix in _CAT_SUFFIXES:
                    if name.endswith(suffix) and len(name) > len(suffix):
                        name = name[: -len(suffix)]
                        break
                result[col] = name.strip("_") or norm
                break
    return result


def _row_to_project(row: Mapping[str, Any], mapping: Dict[str, str],
                    cat_cols: Dict[str, str], index: int) -> Project:
    kwargs: Dict[str, Any] = {}
    raw_name = row.get(mapping["name"], "") if "name" in mapping else ""
    kwargs["name"] = str(raw_name).strip() or f"project_{index + 1}"
    for field_name in ("city", "area", "business_circle_type"):
        kwargs[field_name] = str(row.get(mapping[field_name], "")).strip() if field_name in mapping else ""

    for field_name in _NUMERIC_FIELDS:
        value = _parse_number(row.get(mapping[field_name])) if field_name in mapping else None
        if value is not None and field_name in RATIO_FIELDS:
            value = _ratio(value)
        if value is None:
            if field_name in _REQUIRED_POSITIVE:
                raise ValueError(f"missing required value '{field_name}'")
            value = 0.0
        kwargs[field_name] = float(value)

    if kwargs["avg_item_price"] <= 0 or kwargs["daily_customers"] <= 0:
        raise ValueError("avg_item_price and daily_customers must be positive")

    categories: Dict[str, float] = {}
    for col, cat_name in cat_cols.items():
        value = _parse_number(row.get(col))
        if value is None:
            continue
        categories[cat_name] = value
    if sum(categories.values()) > 1.5:
        categories = {k: v / 100.0 for k, v in categories.items()}
    kwargs["categories"] = categories

    return Project(**kwargs)


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Bulk import projects from CSV (default template: src/data/template.csv).

    Each row becomes one Project. Column headers are matched case-insensitively
    against Project field names and common aliases. Category columns named
    'category_<name>[_ratio]' populate the category proportions. Rows that cannot
    be converted are skipped with a message on stderr.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="gbk")

    columns = [str(c) for c in frame.columns]
    mapping = _column_map(columns)
    cat_cols = _category_columns(columns)

    projects: List[Project] = []
    for idx, row in enumerate(frame.to_dict(orient="records")):
        try:
            projects.append(_row_to_project(row, mapping, cat_cols, idx))
        except ValueError as exc:
            print(f"[import] skipped row {idx + 2}: {exc}", file=sys.stderr)
    return projects
