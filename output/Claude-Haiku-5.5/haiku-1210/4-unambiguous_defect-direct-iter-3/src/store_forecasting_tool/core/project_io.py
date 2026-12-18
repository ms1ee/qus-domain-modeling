"""Project persistence (JSON) and bulk CSV import."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import Project
from .validation import validate_project

_PACKAGE_SRC = Path(__file__).resolve().parents[2]  # <task root>/src
DATA_DIR = _PACKAGE_SRC / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"

# Defaults used when an optional CSV cell is empty.
DEFAULTS: dict[str, Any] = {
    "city": "",
    "area": "",
    "business_circle_type": "commercial",
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 35.0,
    "daily_customers": 600.0,
    "conversion_rate": 0.3,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 15000.0,
    "monthly_labor_cost": 40000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.06,
    "platform_fee_rate": 0.03,
    "initial_investment": 300000.0,
}
TEXT_FIELDS = ("city", "area", "business_circle_type")
NUMERIC_FIELDS = tuple(f for f in DEFAULTS if f not in TEXT_FIELDS)
PERCENT_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "store_name", "project_name", "store", "shop_name"),
    "city": ("city", "city_name"),
    "area": ("area", "region", "district", "area_region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "circle_type",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon", "long"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price",
                       "customer_unit_price", "average_price"),
    "daily_customers": ("daily_customers", "daily_exposure", "daily_traffic",
                        "daily_passersby", "daily_potential_customers"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate",
                        "order_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio",
                              "food_cost_ratio", "ingredient_cost"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio", "packaging_cost"),
    "monthly_rent": ("monthly_rent", "rent", "rent_monthly"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor",
                           "salary_cost"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost",
                               "promotion_cost", "monthly_promotion_cost"),
    "commission_rate": ("commission_rate", "platform_commission_rate", "commission"),
    "platform_fee_rate": ("platform_fee_rate", "service_fee_rate", "payment_fee_rate"),
    "initial_investment": ("initial_investment", "investment", "capex", "initial_capital"),
}
CATEGORY_COLUMN_ALIASES = ("categories", "category_mix", "category_composition")
_CATEGORY_RATIO_SUFFIXES = ("_ratio", "_proportion", "_share", "_pct", "_percent")


# ---------------------------------------------------------------------------
# JSON persistence
# ---------------------------------------------------------------------------

def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip())
    return cleaned or "project"


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save a project as ``<directory>/<name>.json`` and return the file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_filename(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: str | Path, directory: str | Path | None = None) -> Project:
    """Load a project from a JSON file path or from a project name in the projects folder."""
    base_dir = Path(directory) if directory else PROJECTS_DIR
    raw = Path(path_or_name)
    candidates = [raw, base_dir / raw, base_dir / f"{raw.name}.json", base_dir / raw.with_suffix(".json")]
    for candidate in candidates:
        if candidate.is_file():
            with candidate.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
            return Project.from_dict(data)
    raise FileNotFoundError(f"Project file not found: {path_or_name}")


def list_project_files(directory: str | Path | None = None) -> list[Path]:
    """List saved project JSON files."""
    base_dir = Path(directory) if directory else PROJECTS_DIR
    if not base_dir.is_dir():
        return []
    return sorted(base_dir.glob("*.json"))


# ---------------------------------------------------------------------------
# Category parsing
# ---------------------------------------------------------------------------

def parse_categories(text: str) -> dict[str, float]:
    """Parse ``"Rice Bowls:0.5, Noodles:0.3, Drinks:0.2"`` into a dictionary."""
    result: dict[str, float] = {}
    for chunk in re.split(r"[;,|]", text or ""):
        chunk = chunk.strip()
        if not chunk:
            continue
        if ":" in chunk:
            name, value = chunk.rsplit(":", 1)
        elif "=" in chunk:
            name, value = chunk.rsplit("=", 1)
        else:
            raise ValueError(f"Invalid category entry '{chunk}'; use name:ratio")
        name = name.strip()
        if not name:
            raise ValueError(f"Category name missing in '{chunk}'")
        try:
            ratio = float(value.strip().rstrip("%"))
        except ValueError as exc:
            raise ValueError(f"Category ratio is not numeric in '{chunk}'") from exc
        if ratio < 0:
            raise ValueError(f"Category ratio must not be negative in '{chunk}'")
        result[name] = ratio
    if not result:
        raise ValueError("No categories were provided.")
    return result


# ---------------------------------------------------------------------------
# CSV import
# ---------------------------------------------------------------------------

def _normalize_header(header: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(header).strip().lower()).strip("_")


def _match_column(norm_headers: dict[str, str], aliases: tuple[str, ...]) -> str | None:
    for alias in aliases:
        if alias in norm_headers:
            return norm_headers[alias]
    for alias in aliases:
        for norm, original in norm_headers.items():
            if norm.startswith(alias + "_"):
                return original
    return None


def _read_csv(path: Path) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, keep_default_na=False, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Could not decode CSV file: {path}")


def _cell(row: pd.Series, column: str | None) -> str:
    if column is None:
        return ""
    value = row[column]
    return "" if value is None else str(value).strip()


def _project_from_row(
    row: pd.Series,
    columns: dict[str, str | None],
    category_columns: dict[str, str],
    categories_column: str | None,
    line_no: int,
) -> Project:
    name = _cell(row, columns["name"]) or f"store_{line_no}"

    values: dict[str, Any] = {}
    for field in TEXT_FIELDS:
        values[field] = _cell(row, columns[field]) or DEFAULTS[field]

    for field in NUMERIC_FIELDS:
        raw = _cell(row, columns[field]).replace(",", "")
        if raw == "":
            values[field] = float(DEFAULTS[field])
            continue
        is_percent_sign = raw.endswith("%")
        raw = raw.rstrip("%").strip()
        try:
            value = float(raw)
        except ValueError:
            raise ValueError(f"{field} is not numeric: {raw!r}") from None
        if is_percent_sign:
            value /= 100.0
        elif field in PERCENT_FIELDS and 1.0 < value <= 100.0:
            value /= 100.0
        values[field] = value

    categories: dict[str, float] = {}
    for label, column in category_columns.items():
        raw = _cell(row, column).replace(",", "")
        if raw == "":
            continue
        try:
            ratio = float(raw.rstrip("%"))
        except ValueError:
            raise ValueError(f"category '{label}' ratio is not numeric: {raw!r}") from None
        if ratio > 0:
            categories[label] = ratio
    if not categories:
        text = _cell(row, categories_column)
        if text:
            categories = parse_categories(text)
    if not categories:
        categories = {"General": 1.0}

    return Project(name=name, categories=categories, **values)


def import_projects_from_csv(path: str | Path) -> tuple[list[Project], list[str]]:
    """Bulk-import projects from a CSV file.

    Columns are matched by normalised header names (see ``FIELD_ALIASES``).
    Category ratios may be given as ``category_<name>`` columns or as a single
    ``categories`` column such as ``"Rice Bowls:0.5;Noodles:0.3"``.

    Returns ``(projects, messages)``; messages describe skipped rows and warnings.
    """
    csv_path = Path(path)
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    df = _read_csv(csv_path)
    messages: list[str] = []
    projects: list[Project] = []
    if df.empty:
        messages.append("The CSV file contains no data rows.")
        return projects, messages

    norm_headers: dict[str, str] = {}
    for column in df.columns:
        norm_headers.setdefault(_normalize_header(column), column)

    columns = {
        field: _match_column(norm_headers, aliases) for field, aliases in FIELD_ALIASES.items()
    }
    categories_column = _match_column(norm_headers, CATEGORY_COLUMN_ALIASES)

    category_columns: dict[str, str] = {}
    for norm, original in norm_headers.items():
        if norm in CATEGORY_COLUMN_ALIASES:
            continue
        if norm.startswith("category_") or norm.startswith("cat_"):
            label = norm.split("_", 1)[1]
            for suffix in _CATEGORY_RATIO_SUFFIXES:
                if label.endswith(suffix):
                    label = label[: -len(suffix)]
            if label:
                category_columns[label] = original

    for position, (_, row) in enumerate(df.iterrows()):
        line_no = position + 2  # header is line 1
        try:
            project = _project_from_row(row, columns, category_columns, categories_column, line_no)
        except ValueError as exc:
            messages.append(f"Row {line_no} skipped: {exc}")
            continue
        errors, warnings = validate_project(project)
        for warning in warnings:
            messages.append(f"Row {line_no} ({project.name}) warning: {warning}")
        if errors:
            messages.append(f"Row {line_no} ({project.name}) skipped: {'; '.join(errors)}")
            continue
        projects.append(project)

    return projects, messages
