"""Project file persistence (JSON) and bulk CSV import."""

from __future__ import annotations

import csv
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .project_models import NUMERIC_FIELDS, Project

_SRC_DIR = Path(__file__).resolve().parents[2]
PROJECTS_DIR = _SRC_DIR / "data" / "projects"
TEMPLATE_PATH = _SRC_DIR / "data" / "template.csv"

REQUIRED_FIELDS = ("name", "city", "area", "business_circle_type", "longitude", "latitude")

FIELD_ALIASES = {
    "name": ("name", "store_name", "project_name", "store"),
    "area": ("area", "region", "district"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "circle_type",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_passenger_flow", "passenger_flow"),
}

STRING_FIELDS = ("name", "city", "area", "business_circle_type")
_IMPORTABLE_NUMERIC = tuple(NUMERIC_FIELDS)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def slugify(name: str) -> str:
    """Make a filesystem-safe file stem from a project name."""
    slug = re.sub(r"[^\w\-]+", "_", name.strip()).strip("_")
    return slug or "project"


def list_project_files(directory: Optional[Path] = None) -> List[Path]:
    """List JSON project files in the projects directory."""
    target = Path(directory) if directory else PROJECTS_DIR
    if not target.exists():
        return []
    return sorted(target.glob("*.json"))


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project to ``<directory>/<name>.json`` and return the path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{slugify(project.name)}.json"
    project.file_path = str(path)
    project.updated_at = _now()
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Project file not found: {file_path}")
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {file_path}: {exc}") from exc
    try:
        project = Project.from_dict(data)
    except TypeError as exc:
        raise ValueError(f"Project file {file_path} is missing required fields: {exc}") from exc
    project.file_path = str(file_path)
    return project


def _normalize_header(key: str) -> str:
    return re.sub(r"[\s\-]+", "_", key.strip().lower())


def _ratio_value(text) -> float:
    raw = str(text).strip()
    is_percent = raw.endswith("%")
    value = float(raw.rstrip("%").strip())
    if is_percent:
        return value / 100.0
    return value / 100.0 if value > 1 else value


def _to_number(field_name: str, text) -> float:
    raw = str(text).strip().replace(",", "")
    is_percent = raw.endswith("%")
    if is_percent:
        raw = raw[:-1].strip()
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"column '{field_name}' must be numeric, got '{text}'") from exc
    if is_percent:
        value /= 100.0
    elif ("rate" in field_name or "ratio" in field_name) and value > 1:
        value /= 100.0
    return value


def _parse_category_text(text: str) -> Dict[str, float]:
    text = text.strip()
    if text.startswith("{"):
        data = json.loads(text)
        return {str(k): _ratio_value(v) for k, v in data.items()}
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", text):
        if not part.strip():
            continue
        separator = ":" if ":" in part else "="
        name, _, value = part.partition(separator)
        result[name.strip()] = _ratio_value(value)
    return result


def _parse_categories(row: Dict[str, str]) -> Dict[str, float]:
    if row.get("categories"):
        return _parse_category_text(row["categories"])
    categories: Dict[str, float] = {}
    for key, value in row.items():
        if key.startswith("category_") and value not in (None, ""):
            categories[key[len("category_"):]] = _ratio_value(value)
    return categories


def _row_to_project(row: Dict[str, str]) -> Project:
    kwargs: Dict[str, object] = {}
    for field_name in STRING_FIELDS + _IMPORTABLE_NUMERIC:
        aliases = FIELD_ALIASES.get(field_name, (field_name,))
        value = None
        for alias in aliases:
            if alias in row and row[alias] not in (None, ""):
                value = row[alias]
                break
        if value is None:
            continue
        if field_name in _IMPORTABLE_NUMERIC:
            kwargs[field_name] = _to_number(field_name, value)
        else:
            kwargs[field_name] = str(value)

    for required in REQUIRED_FIELDS:
        if required not in kwargs:
            raise ValueError(f"missing required value '{required}'")

    categories = _parse_categories(row)
    if categories:
        kwargs["categories"] = categories
    return Project(**kwargs)


def import_projects_from_csv(csv_path) -> Tuple[List[Project], List[str]]:
    """Bulk import projects from a CSV file.

    Returns ``(projects, errors)``. Rows that cannot be parsed are skipped and
    described in ``errors``. Headers are matched case-insensitively and accept
    the Project field names plus common aliases.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")

    projects: List[Project] = []
    errors: List[str] = []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row")
        for line_no, raw_row in enumerate(reader, start=2):
            row = {}
            for key, value in raw_row.items():
                if key is None:
                    continue
                row[_normalize_header(key)] = value.strip() if isinstance(value, str) else value
            if not any(v not in (None, "") for v in row.values()):
                continue
            try:
                projects.append(_row_to_project(row))
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                errors.append(f"Row {line_no}: {exc}")
    return projects, errors
