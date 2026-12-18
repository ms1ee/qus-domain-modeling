"""Project persistence (JSON files) and bulk CSV import."""

from __future__ import annotations

import csv
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from .project_models import NUMERIC_FIELDS, RATIO_FIELDS, Project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

REQUIRED_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
REQUIRED_NUMERIC_FIELDS = (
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

# Accepted CSV header aliases for each model field (normalised header names).
FIELD_ALIASES: Dict[str, Tuple[str, ...]] = {
    "name": ("name", "store_name", "project_name", "store"),
    "city": ("city",),
    "area": ("area", "region"),
    "business_circle_type": (
        "business_circle_type",
        "business_district_type",
        "business_circle",
        "district_type",
    ),
    "longitude": ("longitude", "lng", "lon"),
    "latitude": ("latitude", "lat"),
    "avg_item_price": ("avg_item_price", "average_item_price", "avg_price", "unit_price"),
    "daily_customers": ("daily_customers", "daily_traffic", "passing_customers"),
    "conversion_rate": ("conversion_rate", "in_store_conversion_rate"),
    "ingredient_cost_ratio": ("ingredient_cost_ratio", "ingredient_ratio"),
    "packaging_cost_ratio": ("packaging_cost_ratio", "packaging_ratio"),
    "monthly_rent": ("monthly_rent", "rent"),
    "monthly_labor_cost": ("monthly_labor_cost", "labor_cost", "monthly_labor"),
    "monthly_marketing_cost": ("monthly_marketing_cost", "marketing_cost", "monthly_marketing"),
    "commission_rate": ("commission_rate",),
    "platform_fee_rate": ("platform_fee_rate", "platform_rate"),
    "initial_investment": ("initial_investment", "investment"),
    "subsidy_rate": ("subsidy_rate", "platform_subsidy_rate"),
    "price_elasticity_coefficient": ("price_elasticity_coefficient", "price_elasticity"),
    "category_influence_factor": ("category_influence_factor", "category_factor"),
}

CATEGORY_HEADER_PATTERN = re.compile(
    r"^\s*(?:category|cat)\s*[_\-:\s]\s*(.+?)\s*$", re.IGNORECASE
)


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def sanitize_file_stem(name: str) -> str:
    """Convert a project name into a filesystem-safe file stem."""
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip()).strip("_")
    return cleaned or "project"


def project_file_path(name: str) -> Path:
    """Return the default JSON path for a project name."""
    return PROJECTS_DIR / f"{sanitize_file_stem(name)}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written path."""
    target_dir = Path(directory) if directory is not None else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{sanitize_file_stem(project.name)}.json"

    now = _now_iso()
    created_at = now
    if path.is_file():
        try:
            created_at = json.loads(path.read_text(encoding="utf-8")).get("created_at", now)
        except (json.JSONDecodeError, OSError, AttributeError):
            created_at = now

    payload = {
        "project_id": sanitize_file_stem(project.name),
        "created_at": created_at,
        "updated_at": now,
        "project": project.to_dict(),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or a saved project name."""
    candidate = Path(str(name_or_path))
    if candidate.is_file():
        path = candidate
    else:
        path = project_file_path(str(name_or_path))
    if not path.is_file():
        raise FileNotFoundError(f"Project file not found: {path}")

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Project file is not valid JSON: {path}") from exc

    data = payload.get("project", payload) if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise ValueError(f"Unsupported project file layout: {path}")
    return Project.from_dict(data)


def list_saved_projects() -> List[str]:
    """Return the names (file stems) of all saved projects."""
    if not PROJECTS_DIR.is_dir():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))


# ---------------------------------------------------------------- CSV import

def _normalize_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", header.strip().lower())


def _parse_number(text: str, ratio: bool = False) -> float:
    cleaned = text.strip().replace(",", "")
    is_percent = cleaned.endswith("%")
    if is_percent:
        cleaned = cleaned[:-1].strip()
    value = float(cleaned)
    if is_percent:
        return value / 100.0
    if ratio and value > 1.0:
        return value / 100.0
    return value


def _build_column_map(headers: List[str]):
    normalized = [_normalize_header(header) for header in headers]
    column_map: Dict[str, int] = {}
    for field_name, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                column_map[field_name] = normalized.index(alias)
                break

    used = set(column_map.values())
    json_index: Optional[int] = None
    category_columns: List[Tuple[int, str]] = []
    for idx, (raw, norm) in enumerate(zip(headers, normalized)):
        if idx in used:
            continue
        if norm == "categories":
            json_index = idx
            continue
        match = CATEGORY_HEADER_PATTERN.match(raw)
        if match:
            category_columns.append((idx, match.group(1)))
    return column_map, json_index, category_columns


def _row_to_project(row, column_map, json_index, category_columns) -> Project:
    def cell(field_name: str) -> str:
        idx = column_map.get(field_name)
        if idx is None or idx >= len(row):
            return ""
        return row[idx].strip()

    kwargs: Dict[str, object] = {}
    for field_name in REQUIRED_TEXT_FIELDS:
        text = cell(field_name)
        if not text:
            raise ValueError(f"'{field_name}' is empty")
        kwargs[field_name] = text

    for field_name in NUMERIC_FIELDS:
        text = cell(field_name)
        if not text:
            if field_name in REQUIRED_NUMERIC_FIELDS:
                raise ValueError(f"'{field_name}' is empty")
            continue
        try:
            kwargs[field_name] = _parse_number(text, ratio=field_name in RATIO_FIELDS)
        except ValueError as exc:
            raise ValueError(f"'{field_name}' has an invalid number '{text}'") from exc

    categories: Dict[str, float] = {}
    if json_index is not None and json_index < len(row) and row[json_index].strip():
        try:
            raw_categories = json.loads(row[json_index])
        except json.JSONDecodeError as exc:
            raise ValueError("'categories' is not valid JSON") from exc
        categories.update({str(k): float(v) for k, v in dict(raw_categories).items()})
    for idx, category_name in category_columns:
        if idx < len(row) and row[idx].strip():
            categories[category_name] = _parse_number(row[idx], ratio=True)
    kwargs["categories"] = categories

    return Project(**kwargs)


def load_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Bulk-import projects from a CSV file.

    Key metrics are extracted by header name (aliases accepted). Category
    proportions are read from columns named ``category_<name>`` (or a
    ``categories`` JSON column). Percent strings and ratios given as whole
    numbers (e.g. 30 for 30%) are normalised to proportions.

    Defaults to the template at ``src/data/template.csv``.
    """
    path = Path(csv_path) if csv_path is not None else TEMPLATE_CSV_PATH
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")

    projects: List[Project] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        try:
            headers = next(reader)
        except StopIteration:
            return projects

        column_map, json_index, category_columns = _build_column_map(headers)
        missing = [
            field_name
            for field_name in REQUIRED_TEXT_FIELDS + REQUIRED_NUMERIC_FIELDS
            if field_name not in column_map
        ]
        if missing:
            raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

        for line_no, row in enumerate(reader, start=2):
            if not any(cell.strip() for cell in row):
                continue
            try:
                projects.append(_row_to_project(row, column_map, json_index, category_columns))
            except ValueError as exc:
                raise ValueError(f"Line {line_no}: {exc}") from exc
    return projects
