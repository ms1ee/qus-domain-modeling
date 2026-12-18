"""Project file I/O: JSON save/load under src/data/projects/ and CSV bulk import."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_DEPRECIATION_MONTHS,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    RATE_FIELDS,
    Project,
)

_THIS_FILE = Path(__file__).resolve()
SRC_DIR = _THIS_FILE.parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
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
OPTIONAL_NUMERIC_DEFAULTS: Dict[str, float] = {
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    "depreciation_months": DEFAULT_DEPRECIATION_MONTHS,
}
_KNOWN_HEADERS = set(TEXT_FIELDS) | set(REQUIRED_NUMERIC_FIELDS) | set(OPTIONAL_NUMERIC_DEFAULTS) | {"categories"}


def project_file_path(name: str) -> Path:
    """Path of the JSON file for a project name inside src/data/projects/."""
    safe = re.sub(r"[^\w\-. ]+", "_", str(name).strip()) or "project"
    return PROJECTS_DIR / f"{safe}.json"


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON. Defaults to src/data/projects/<name>.json."""
    target = Path(path) if path else project_file_path(project.name)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return target


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name in src/data/projects/."""
    candidate = Path(name_or_path)
    if not candidate.exists():
        candidate = project_file_path(str(name_or_path))
    if not candidate.exists():
        raise FileNotFoundError(f"Project file not found: {name_or_path}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Names of projects saved in src/data/projects/."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))


def _normalize_header(header: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(header).strip().lower())


def _parse_number(raw: Any, field_name: str) -> float:
    text = str(raw).strip().replace(",", "")
    if not text:
        raise ValueError(f"Missing numeric value for '{field_name}'.")
    is_percent = text.endswith("%")
    if is_percent:
        text = text[:-1].strip()
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"Invalid number for '{field_name}': {raw!r}") from exc
    if is_percent:
        value /= 100.0
    elif field_name in RATE_FIELDS and value > 1.0:
        value /= 100.0
    return value


def _parse_category_text(raw: str) -> Dict[str, float]:
    text = raw.strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return {str(k).strip(): _parse_number(v, "category") for k, v in parsed.items()}
    except (ValueError, TypeError):
        pass
    categories: Dict[str, float] = {}
    for part in re.split(r"[;|,]", text):
        if ":" in part:
            key, value = part.split(":", 1)
        elif "=" in part:
            key, value = part.split("=", 1)
        else:
            continue
        if key.strip():
            categories[key.strip()] = _parse_number(value, "category")
    return categories


def _collect_categories(values: Dict[str, str]) -> Dict[str, float]:
    categories: Dict[str, float] = {}
    for header, raw in values.items():
        if not raw or header in _KNOWN_HEADERS:
            continue
        if header == "categories":
            categories.update(_parse_category_text(raw))
            continue
        if header.startswith("category_"):
            name = header[len("category_"):]
        elif header.endswith(("_ratio", "_share", "_proportion")):
            name = header.rsplit("_", 1)[0]
        else:
            continue
        if name:
            categories[name] = _parse_number(raw, "category")
    return categories


def _build_project_from_row(values: Dict[str, str], row_no: int) -> Project:
    data: Dict[str, Any] = {field: values.get(field, "") for field in TEXT_FIELDS}
    if not data["name"]:
        data["name"] = f"store_{row_no}"
    for field in REQUIRED_NUMERIC_FIELDS:
        raw = values.get(field, "")
        if raw == "":
            raise ValueError(f"Row {row_no}: missing required column or value '{field}'.")
        try:
            data[field] = _parse_number(raw, field)
        except ValueError as exc:
            raise ValueError(f"Row {row_no}: {exc}") from exc
    for field, default in OPTIONAL_NUMERIC_DEFAULTS.items():
        raw = values.get(field, "")
        data[field] = _parse_number(raw, field) if raw else default
    data["depreciation_months"] = int(round(float(data["depreciation_months"])))
    data["categories"] = _collect_categories(values)
    return Project(**data)


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Bulk-import projects from a CSV file (defaults to src/data/template.csv).

    Column headers are matched case-insensitively. Category ratios are read from
    ``category_<name>`` / ``<name>_ratio`` columns or a ``categories`` column such as
    ``A:0.5;B:0.5``. Rate values given as percentages are converted automatically.
    """
    path = Path(csv_path) if csv_path else TEMPLATE_CSV_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    headers = {column: _normalize_header(column) for column in frame.columns}
    projects: List[Project] = []
    for idx, row in frame.iterrows():
        values = {headers[column]: str(row[column]).strip() for column in frame.columns}
        if not any(values.values()):
            continue
        projects.append(_build_project_from_row(values, idx + 1))
    return projects
