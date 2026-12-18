"""Project persistence (JSON) and bulk CSV import."""

from __future__ import annotations

import json
import re
import warnings
from pathlib import Path
from typing import Any

import pandas as pd

from .paths import PROJECTS_DIR, TEMPLATE_CSV_PATH
from .project_models import NUMERIC_FIELD_NAMES, TEXT_FIELD_NAMES, Project

RATE_FIELDS = frozenset(
    {
        "conversion_rate",
        "ingredient_cost_ratio",
        "packaging_cost_ratio",
        "commission_rate",
        "platform_fee_rate",
        "subsidy_rate",
    }
)
REQUIRED_NUMERIC = frozenset(
    {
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
    }
)
OPTIONAL_NUMERIC_DEFAULTS: dict[str, float] = {
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}
FIELD_ALIASES = {
    "region": "area",
    "district": "area",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "lat": "latitude",
    "item_price": "avg_item_price",
    "avg_price": "avg_item_price",
    "customers_per_day": "daily_customers",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
}


def ensure_projects_dir() -> Path:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return PROJECTS_DIR


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip()).strip("_")
    return stem or "project"


def save_project(project: Project, path: str | Path | None = None) -> Path:
    """Save a project as JSON. Default location: src/data/projects/<name>.json."""
    if path is None:
        target = ensure_projects_dir() / f"{_safe_stem(project.name)}.json"
    else:
        target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(path_or_name: str | Path) -> Project:
    """Load a project from a JSON path or from a project name under the projects directory."""
    candidate = Path(path_or_name)
    candidates = [candidate]
    if not candidate.is_absolute():
        candidates.append(PROJECTS_DIR / candidate)
        candidates.append(PROJECTS_DIR / f"{candidate}.json")
    for item in candidates:
        if item.is_file():
            with open(item, "r", encoding="utf-8") as handle:
                data: dict[str, Any] = json.load(handle)
            return Project.from_dict(data)
    raise FileNotFoundError(f"Project file not found: {path_or_name}")


def list_project_files() -> list[Path]:
    ensure_projects_dir()
    return sorted(PROJECTS_DIR.glob("*.json"))


def _normalize_header(header: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _parse_number(text: Any, is_rate: bool) -> float:
    s = str(text).strip().replace(",", "")
    is_percent = s.endswith("%")
    if is_percent:
        s = s[:-1].strip()
    value = float(s)
    if is_percent:
        return value / 100.0
    if is_rate and value > 1.0:
        return value / 100.0
    return value


def _parse_categories(text: str) -> dict[str, float]:
    s = text.strip()
    if not s:
        return {}
    if s.startswith("{"):
        return {str(k): float(v) for k, v in json.loads(s).items()}
    result: dict[str, float] = {}
    for part in re.split(r"[;|]", s):
        if not part.strip():
            continue
        name, sep, ratio = part.rpartition(":")
        if not sep or not name.strip():
            raise ValueError(f"cannot parse category entry '{part}' (expected name:ratio)")
        result[name.strip()] = _parse_number(ratio, True)
    return result


def _row_to_project(row: dict[str, str], index: int) -> Project:
    values: dict[str, Any] = {}
    categories: dict[str, float] = {}
    category_text = ""

    for raw_key, text in row.items():
        if raw_key.startswith("category_"):
            name = raw_key[len("category_"):]
            if name and str(text).strip():
                categories[name] = _parse_number(text, True)
            continue
        if raw_key == "categories":
            category_text = str(text)
            continue
        key = FIELD_ALIASES.get(raw_key, raw_key)
        if key in TEXT_FIELD_NAMES:
            values[key] = str(text).strip()
        elif key in NUMERIC_FIELD_NAMES and str(text).strip():
            values[key] = _parse_number(text, key in RATE_FIELDS)

    if not categories and category_text.strip():
        categories = _parse_categories(category_text)
    values["categories"] = categories

    for key in NUMERIC_FIELD_NAMES:
        if key in values:
            continue
        if key in OPTIONAL_NUMERIC_DEFAULTS:
            values[key] = OPTIONAL_NUMERIC_DEFAULTS[key]
        elif key in REQUIRED_NUMERIC:
            raise ValueError(f"missing value for '{key}'")

    for key in TEXT_FIELD_NAMES:
        values.setdefault(key, "")
    if not values["name"]:
        values["name"] = f"imported_store_{index}"

    return Project(**values)


def import_projects_from_csv(csv_path: str | Path | None = None) -> list[Project]:
    """Bulk import projects from CSV. Default template: src/data/template.csv.

    Rows that cannot be converted are skipped with a warning.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame.columns = [_normalize_header(col) for col in frame.columns]

    projects: list[Project] = []
    for index, record in enumerate(frame.to_dict(orient="records"), start=1):
        row = {str(k): ("" if v is None else str(v)) for k, v in record.items()}
        if all(not v.strip() for v in row.values()):
            continue
        try:
            projects.append(_row_to_project(row, index))
        except (ValueError, TypeError, KeyError) as exc:
            warnings.warn(f"CSV row {index} skipped: {exc}")
    return projects
