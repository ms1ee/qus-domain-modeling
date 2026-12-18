"""Project JSON persistence and CSV bulk import."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Union

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORIES,
    DEFAULT_PROJECT_VALUES,
    STRING_FIELDS,
    Project,
    normalize_categories,
)

PACKAGE_ROOT = Path(__file__).resolve().parents[2]  # the src/ directory
DATA_DIR = PACKAGE_ROOT / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

COLUMN_ALIASES: Dict[str, str] = {
    "store_name": "name",
    "store": "name",
    "region": "area",
    "business_district_type": "business_circle_type",
    "district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lon": "longitude",
    "lng": "longitude",
    "lat": "latitude",
    "item_price": "avg_item_price",
    "avg_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_exposure": "daily_customers",
    "in_store_conversion_rate": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
}


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip())
    return cleaned or "project"


def project_path(name: str, directory: Optional[Path] = None) -> Path:
    """Return the JSON file path of a project name."""
    base = Path(directory) if directory else PROJECTS_DIR
    return base / f"{_safe_filename(name)}.json"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON under src/data/projects/ and return the file path."""
    path = project_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(project.to_json(), encoding="utf-8")
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by name (from the projects directory) or by explicit JSON path."""
    candidate = Path(name_or_path)
    if candidate.is_file():
        path = candidate
    else:
        path = project_path(str(name_or_path))
    if not path.is_file():
        raise FileNotFoundError(f"Project file not found: {path}")
    data: Mapping[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_projects(directory: Optional[Path] = None) -> List[str]:
    """Return the names of saved projects."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.is_dir():
        return []
    return sorted(p.stem for p in base.glob("*.json"))


def _normalize_header(header: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _parse_number(raw: Any, default: float, label: str) -> float:
    text = str(raw).strip()
    if text == "":
        return float(default)
    is_percent = text.endswith("%")
    text = text.rstrip("%").replace(",", "").strip()
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"Invalid number for {label}: {raw!r}") from exc
    return value / 100.0 if is_percent else value


def _parse_category_text(text: str) -> Dict[str, float]:
    text = text.strip()
    result: Dict[str, float] = {}
    if text.startswith("{"):
        for key, value in json.loads(text).items():
            result[str(key)] = float(value)
        return result
    for token in re.split(r"[;,]", text):
        if ":" not in token:
            continue
        name, ratio = token.rsplit(":", 1)
        if name.strip():
            result[name.strip()] = _parse_number(ratio, 0.0, f"category ratio '{name.strip()}'")
    return result


def _categories_from_row(row: Mapping[str, Any], data: Mapping[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    text = data.get("categories", "")
    if text:
        categories = _parse_category_text(text)
    else:
        for key, value in row.items():
            if key.startswith("category_") and str(value).strip():
                categories[key[len("category_"):]] = _parse_number(value, 0.0, key)
    normalized = normalize_categories(categories)
    return normalized if normalized else dict(DEFAULT_CATEGORIES)


def _row_to_project(row: Mapping[str, Any], index: int) -> Project:
    data: Dict[str, str] = {}
    for key, value in row.items():
        data[COLUMN_ALIASES.get(key, key)] = str(value).strip()
    name = data.get("name") or f"imported_store_{index + 1}"
    categories = _categories_from_row(row, data)
    kwargs: Dict[str, Any] = {}
    for field_name, default in DEFAULT_PROJECT_VALUES.items():
        raw = data.get(field_name, "")
        if field_name in STRING_FIELDS:
            kwargs[field_name] = raw if raw else str(default)
        else:
            kwargs[field_name] = _parse_number(raw, float(default), field_name)
    return Project(name=name, categories=categories, **kwargs)


def import_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Bulk import projects from CSV (defaults to src/data/template.csv)."""
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_header(column) for column in frame.columns]
    projects: List[Project] = []
    for index, row in enumerate(frame.to_dict(orient="records")):
        projects.append(_row_to_project(row, index))
    return projects
