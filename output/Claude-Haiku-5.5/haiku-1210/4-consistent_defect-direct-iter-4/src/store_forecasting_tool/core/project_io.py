"""Project JSON persistence and CSV bulk import."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    NUMERIC_FIELDS,
    TEXT_FIELDS,
    Project,
)

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

RATE_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
}

NUMERIC_DEFAULTS: dict[str, float] = {
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}

FIELD_ALIASES: dict[str, list[str]] = {
    "name": ["name", "store_name", "project_name", "store"],
    "city": ["city"],
    "area": ["area", "region", "district"],
    "business_circle_type": ["business_circle_type", "business_district_type", "business_circle", "district_type"],
    "longitude": ["longitude", "lng", "lon"],
    "latitude": ["latitude", "lat"],
    "avg_item_price": ["avg_item_price", "average_price", "avg_price", "unit_price"],
    "daily_customers": ["daily_customers", "daily_traffic", "exposure", "daily_passengers"],
    "conversion_rate": ["conversion_rate", "in_store_conversion_rate"],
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
    "category_influence_factor": ["category_influence_factor"],
}


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name.strip())
    return cleaned or "project"


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value).strip()


def _parse_number(value: Any) -> tuple[float | None, bool]:
    text = _clean_text(value)
    if not text:
        return None, False
    is_percent = text.endswith("%")
    cleaned = text.replace("%", "").replace(",", "").strip()
    try:
        return float(cleaned), is_percent
    except ValueError:
        return None, False


def _number_field(value: Any, field: str, default: float | None) -> float | None:
    number, is_percent = _parse_number(value)
    if number is None:
        return default
    if field in RATE_FIELDS and (is_percent or number > 1.0):
        number /= 100.0
    return number


def _parse_category_text(text: str) -> dict[str, float]:
    text = text.strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return {str(k): float(v) for k, v in data.items()}
    except (ValueError, TypeError):
        pass
    result: dict[str, float] = {}
    for part in re.split(r"[;|]", text):
        if ":" not in part:
            continue
        key, val = part.split(":", 1)
        number, is_percent = _parse_number(val)
        if number is None or not key.strip():
            continue
        if is_percent or number > 1.0:
            number /= 100.0
        result[key.strip()] = number
    return result


def _extract_categories(row: dict[str, Any]) -> dict[str, float]:
    categories: dict[str, float] = {}
    for key, value in row.items():
        for prefix in ("category_", "cat_"):
            if key.startswith(prefix) and len(key) > len(prefix):
                number, is_percent = _parse_number(value)
                if number is None:
                    break
                if is_percent or number > 1.0:
                    number /= 100.0
                if number > 0:
                    categories[key[len(prefix):]] = number
                break
    if not categories and "categories" in row:
        categories = _parse_category_text(_clean_text(row["categories"]))
    total = sum(categories.values())
    if total > 0:
        categories = {k: v / total for k, v in categories.items()}
    return categories


def _pick(row: dict[str, Any], field: str) -> Any:
    for alias in FIELD_ALIASES.get(field, [field]):
        if alias in row and _clean_text(row[alias]):
            return row[alias]
    return None


def _row_to_project(row: dict[str, Any], index: int, default_name: str) -> Project:
    kwargs: dict[str, Any] = {}
    name = _clean_text(_pick(row, "name")) or f"{default_name}_{index}"
    kwargs["name"] = name
    for field in TEXT_FIELDS:
        if field == "name":
            continue
        kwargs[field] = _clean_text(_pick(row, field))
    for field in NUMERIC_FIELDS:
        value = _number_field(_pick(row, field), field, NUMERIC_DEFAULTS.get(field, 0.0))
        kwargs[field] = float(value if value is not None else 0.0)
    kwargs["categories"] = _extract_categories(row)
    return Project(**kwargs)


def _normalize_header(header: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


# ---------------------------------------------------------------- persistence

def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save a project as JSON. Returns the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_filename(project.name)}.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str | Path) -> Project:
    """Load a project from a JSON file path or a project name under PROJECTS_DIR."""
    path = Path(name_or_path)
    if not path.exists():
        path = PROJECTS_DIR / f"{_safe_filename(str(name_or_path))}.json"
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {name_or_path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_projects() -> list[str]:
    """Return the names (file stems) of stored projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))


# ---------------------------------------------------------------- CSV import

def _read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="gbk")


def import_projects_from_csv(path: str | Path = TEMPLATE_PATH) -> list[Project]:
    """Bulk import projects from a CSV file (template: src/data/template.csv).

    Column headers are matched case-insensitively against known field aliases.
    Categories can be given as columns 'category_<name>' (ratio or percent),
    as a 'categories' column ('a:0.4;b:0.6' or JSON). Missing numeric values
    default to 0 (or the model default for optional parameters).
    """
    csv_path = Path(path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")
    frame = _read_csv(csv_path)
    frame.columns = [_normalize_header(c) for c in frame.columns]
    projects: list[Project] = []
    default_name = csv_path.stem
    for index, record in enumerate(frame.to_dict(orient="records"), start=1):
        row = {k: v for k, v in record.items()}
        if not any(_clean_text(v) for v in row.values()):
            continue
        projects.append(_row_to_project(row, index, default_name))
    return projects
