"""Project file storage (JSON) and bulk CSV import."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from .project_models import NUMERIC_FIELDS, RATE_FIELDS, Project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

REQUIRED_CSV_FIELDS = (
    "name",
    "city",
    "area",
    "business_circle_type",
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

COLUMN_ALIASES = {
    "region": "area",
    "district_type": "business_circle_type",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "lat": "latitude",
    "lon": "longitude",
    "lng": "longitude",
    "long": "longitude",
    "price": "avg_item_price",
    "average_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_passenger_flow": "daily_customers",
    "conversion": "conversion_rate",
    "ingredient_ratio": "ingredient_cost_ratio",
    "packaging_ratio": "packaging_cost_ratio",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "commission": "commission_rate",
    "platform_fee": "platform_fee_rate",
    "investment": "initial_investment",
}


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON. Defaults to src/data/projects/<name>.json."""
    target = Path(path) if path else PROJECTS_DIR / f"{project.name}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return target


def resolve_project_path(identifier: Union[str, Path]) -> Path:
    """Resolve a project name or file path to an existing JSON file."""
    text = str(identifier).strip()
    candidate = Path(text)
    if candidate.is_file():
        return candidate
    file_name = text if text.endswith(".json") else f"{text}.json"
    stored = PROJECTS_DIR / file_name
    if stored.is_file():
        return stored
    raise FileNotFoundError(f"Project not found: {text}")


def load_project(identifier: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or a stored project name."""
    path = resolve_project_path(identifier)
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Project file {path} does not contain a JSON object.")
    return Project.from_dict(data)


def list_project_files() -> List[Path]:
    """List stored project JSON files."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))


def _normalize_header(text: Any) -> str:
    key = re.sub(r"[^0-9a-zA-Z]+", "_", str(text).strip().lower()).strip("_")
    return COLUMN_ALIASES.get(key, key)


def _to_float(raw: str, field: str, line: int) -> float:
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(
            f"CSV line {line}: column '{field}' must be numeric, got {raw!r}."
        ) from exc


def _parse_categories(record: Dict[str, str], line: int) -> Dict[str, float]:
    raw = record.get("categories", "").strip()
    categories: Dict[str, float] = {}
    if raw.startswith("{"):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"CSV line {line}: invalid categories JSON.") from exc
        categories = {str(k): _to_float(str(v), "categories", line) for k, v in parsed.items()}
    elif raw:
        for part in re.split(r"[;|]", raw):
            if not part.strip():
                continue
            name, sep, value = part.partition(":")
            if not sep:
                raise ValueError(f"CSV line {line}: category entry {part.strip()!r} needs name:ratio.")
            categories[name.strip()] = _to_float(value.strip(), "categories", line)
    else:
        for key, value in record.items():
            if not key.startswith("category_") or key == "category_influence_factor" or not value:
                continue
            name = key[len("category_"):]
            if name.endswith("_ratio"):
                name = name[: -len("_ratio")]
            if name:
                categories[name] = _to_float(value, key, line)
    if not categories:
        raise ValueError(f"CSV line {line}: no category proportions found.")
    total = sum(categories.values())
    if abs(total - 100.0) <= 1.0:
        categories = {k: v / 100.0 for k, v in categories.items()}
    return categories


def _record_to_project(record: Dict[str, str], line: int) -> Project:
    missing = [f for f in REQUIRED_CSV_FIELDS if not record.get(f)]
    if missing:
        raise ValueError(f"CSV line {line}: missing required values for {', '.join(missing)}.")
    kwargs: Dict[str, Any] = {
        "name": record["name"],
        "city": record["city"],
        "area": record["area"],
        "business_circle_type": record["business_circle_type"],
    }
    for field in NUMERIC_FIELDS:
        raw = record.get(field, "")
        if not raw:
            continue
        value = _to_float(raw, field, line)
        if field in RATE_FIELDS and 1.0 < value <= 100.0:
            value /= 100.0
        kwargs[field] = value
    kwargs["categories"] = _parse_categories(record, line)
    return Project(**kwargs)


def import_projects_from_csv(csv_path: Optional[Union[str, Path]] = None) -> List[Project]:
    """Bulk-import projects from CSV. Defaults to the template src/data/template.csv."""
    path = Path(csv_path) if csv_path else TEMPLATE_PATH
    if not path.is_file():
        raise FileNotFoundError(f"CSV file not found: {path}")
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.columns = [_normalize_header(c) for c in frame.columns]
    projects: List[Project] = []
    for position, (_, row) in enumerate(frame.iterrows(), start=2):
        record = {str(k): str(v).strip() for k, v in row.items()}
        if not any(record.values()):
            continue
        projects.append(_record_to_project(record, position))
    return projects
