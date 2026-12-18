"""Project model, JSON persistence and CSV bulk import."""

from __future__ import annotations

import csv
import json
import re
import uuid
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from .validation import validate_project

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"


@dataclass
class Project:
    """A chain-store project: location, categories, costs and forecast parameters."""

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: Dict[str, float]
    avg_item_price: float
    daily_customers: float
    conversion_rate: float
    ingredient_cost_ratio: float
    packaging_cost_ratio: float
    monthly_rent: float
    monthly_labor_cost: float
    monthly_marketing_cost: float
    commission_rate: float
    platform_fee_rate: float
    initial_investment: float
    subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence: float = 1.0
    project_id: str = ""
    created_at: str = ""
    last_modified_at: str = ""
    file_path: str = ""

    def __post_init__(self) -> None:
        if not self.project_id:
            self.project_id = uuid.uuid4().hex
        now = datetime.now().isoformat(timespec="seconds")
        if not self.created_at:
            self.created_at = now
        if not self.last_modified_at:
            self.last_modified_at = self.created_at

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> "Project":
        names = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in names}
        if "categories" in kwargs and isinstance(kwargs["categories"], dict):
            kwargs["categories"] = {str(k): float(v) for k, v in kwargs["categories"].items()}  # type: ignore[union-attr]
        for key, value in list(kwargs.items()):
            if key not in ("categories", "name", "city", "area", "business_circle_type",
                           "project_id", "created_at", "last_modified_at", "file_path") and value is not None:
                kwargs[key] = float(value)  # type: ignore[arg-type]
        try:
            return cls(**kwargs)  # type: ignore[arg-type]
        except TypeError as exc:
            raise ValueError(f"Invalid project data: {exc}") from exc

    def validate(self) -> Dict[str, List[str]]:
        return validate_project(self)


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name.strip()).strip("_")
    return cleaned or "project"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON and return the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_filename(project.name)}.json"
    project.last_modified_at = datetime.now().isoformat(timespec="seconds")
    project.file_path = str(path)
    payload = {"format_version": 1, "project": project.to_dict()}
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return path


def load_project(path: object) -> Project:
    """Load a project from a JSON file (absolute, relative, or inside PROJECTS_DIR)."""
    file_path = Path(str(path))
    if not file_path.exists() and not file_path.is_absolute():
        file_path = PROJECTS_DIR / file_path
    if not file_path.exists():
        raise FileNotFoundError(f"Project file not found: {file_path}")
    with file_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    body = data.get("project", data) if isinstance(data, dict) else {}
    project = Project.from_dict(body)
    project.file_path = str(file_path)
    return project


def list_project_files() -> List[Path]:
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))


# ---------------------------------------------------------------- CSV import

_ALIASES = {
    "store_name": "name",
    "store": "name",
    "region": "area",
    "district": "business_circle_type",
    "business_district": "business_circle_type",
    "business_district_type": "business_circle_type",
    "business_circle": "business_circle_type",
    "item_price": "avg_item_price",
    "average_item_price": "avg_item_price",
    "customers": "daily_customers",
    "daily_customers_traffic": "daily_customers",
    "conversion": "conversion_rate",
    "rent": "monthly_rent",
    "labor_cost": "monthly_labor_cost",
    "marketing_cost": "monthly_marketing_cost",
    "investment": "initial_investment",
}

_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
_NUMERIC_DEFAULTS: Dict[str, float] = {
    "longitude": 0.0,
    "latitude": 0.0,
    "avg_item_price": 0.0,
    "daily_customers": 0.0,
    "conversion_rate": 0.0,
    "ingredient_cost_ratio": 0.0,
    "packaging_cost_ratio": 0.0,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence": 1.0,
}
_REQUIRED_NUMERIC = ("avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio")


def _normalize_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", key.strip().lower()).strip("_")


def _to_number(text: object) -> Optional[float]:
    if text is None:
        return None
    raw = str(text).strip().replace(",", "")
    if raw == "":
        return None
    is_percent = raw.endswith("%")
    if is_percent:
        raw = raw[:-1]
    value = float(raw)  # raises ValueError on bad input
    return value / 100.0 if is_percent else value


def _parse_categories(data: Dict[str, object], line_no: int) -> Dict[str, float]:
    result: Dict[str, float] = {}
    raw = data.get("categories")
    if raw is not None and str(raw).strip():
        text = str(raw).strip()
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                result = {str(k): float(v) for k, v in obj.items()}
        except (json.JSONDecodeError, ValueError):
            for part in re.split(r"[;|]", text):
                if ":" in part or "=" in part:
                    name, value = re.split(r"[:=]", part, maxsplit=1)
                    try:
                        number = _to_number(value)
                    except ValueError as exc:
                        raise ValueError(f"Line {line_no}: bad category share '{value}'") from exc
                    if number is not None:
                        result[name.strip()] = number
    if not result:
        for key, value in data.items():
            if key.startswith("category_"):
                try:
                    number = _to_number(value)
                except ValueError as exc:
                    raise ValueError(f"Line {line_no}: bad value for '{key}'") from exc
                if number is not None:
                    result[key[len("category_"):] or key] = number
    if not result:
        return {"Uncategorized": 1.0}
    total = sum(result.values())
    if total > 1.5:  # shares given as percentages
        result = {k: v / 100.0 for k, v in result.items()}
    return result


def _row_to_project(data: Dict[str, object], line_no: int) -> Project:
    kwargs: Dict[str, object] = {}
    for name in _TEXT_FIELDS:
        kwargs[name] = str(data.get(name) or "").strip()
    for name, default in _NUMERIC_DEFAULTS.items():
        try:
            number = _to_number(data.get(name))
        except ValueError as exc:
            raise ValueError(f"Line {line_no}: '{name}' is not a number") from exc
        if number is None:
            if name in _REQUIRED_NUMERIC:
                raise ValueError(f"Line {line_no}: missing required value for '{name}'")
            number = default
        kwargs[name] = number
    if not kwargs["name"]:
        kwargs["name"] = f"imported_store_{line_no}"
    kwargs["categories"] = _parse_categories(data, line_no)
    return Project(**kwargs)  # type: ignore[arg-type]


def import_projects_from_csv(csv_path: object = None) -> List[Project]:
    """Bulk-import projects from a CSV file (default: src/data/template.csv).

    Column names are matched case-insensitively. Category shares can be given
    as a ``categories`` column (JSON or ``name:share;name:share``) or as
    ``category_<name>`` columns.
    """
    path = Path(str(csv_path)) if csv_path else TEMPLATE_PATH
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    projects: List[Project] = []
    with path.open("r", newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError("CSV file has no header row.")
        for line_no, row in enumerate(reader, start=2):
            values = [v for v in row.values() if v is not None]
            if not any(str(v).strip() for v in values):
                continue
            normalized: Dict[str, object] = {}
            for original, value in row.items():
                if original is None:
                    continue
                key = _normalize_key(original)
                normalized[_ALIASES.get(key, key)] = value
            projects.append(_row_to_project(normalized, line_no))
    return projects
