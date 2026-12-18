"""Project data model with JSON persistence under src/data/projects/."""

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from .validation import validate_values

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"
PROJECT_SUFFIX = ".json"
TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
NUMERIC_FIELDS = (
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
    "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
)
_INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def safe_filename(name: str) -> str:
    """Replace characters that cannot appear in file names."""
    cleaned = _INVALID_FILENAME_CHARS.sub("_", str(name)).strip()
    return cleaned or "unnamed_project"


def _resolve_project_path(path: Union[str, Path]) -> Path:
    target = Path(path)
    if target.suffix.lower() != PROJECT_SUFFIX:
        target = Path(str(target) + PROJECT_SUFFIX)
    if not target.is_absolute() and target.parent == Path("."):
        target = PROJECTS_DIR / target.name
    return target


@dataclass
class Project:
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
    file_path: str = ""
    created_at: datetime = field(default_factory=datetime.now)
    last_modified_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self) -> None:
        for name in TEXT_FIELDS:
            setattr(self, name, str(getattr(self, name)).strip())
        for name in NUMERIC_FIELDS:
            setattr(self, name, float(getattr(self, name)))
        self.categories = {str(k).strip(): float(v) for k, v in dict(self.categories or {}).items()}
        self.file_path = str(self.file_path or "")

    # ------------------------------------------------------------------ values
    def metric_values(self) -> Dict[str, Any]:
        values: Dict[str, Any] = {name: getattr(self, name) for name in NUMERIC_FIELDS}
        values["categories"] = dict(self.categories)
        return values

    def validate(self) -> Dict[str, List[str]]:
        """Range checks, consistency prompts and benchmark notes for this project."""
        return validate_values(self.metric_values())

    def is_valid(self) -> bool:
        return not self.validate()["errors"]

    # ------------------------------------------------------------ serialization
    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {name: getattr(self, name) for name in TEXT_FIELDS}
        data.update({name: getattr(self, name) for name in NUMERIC_FIELDS})
        data["categories"] = dict(self.categories)
        data["file_path"] = self.file_path
        data["created_at"] = self.created_at.isoformat(timespec="seconds")
        data["last_modified_at"] = self.last_modified_at.isoformat(timespec="seconds")
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        now = datetime.now()

        def _parse_dt(value: Any) -> datetime:
            if isinstance(value, datetime):
                return value
            if value:
                try:
                    return datetime.fromisoformat(str(value))
                except ValueError:
                    pass
            return now

        kwargs: Dict[str, Any] = {name: str(data.get(name, "")) for name in TEXT_FIELDS}
        for name in NUMERIC_FIELDS:
            if name not in data:
                raise ValueError(f"project data is missing field '{name}'")
            kwargs[name] = data[name]
        kwargs["categories"] = dict(data.get("categories") or {})
        kwargs["file_path"] = str(data.get("file_path", ""))
        kwargs["created_at"] = _parse_dt(data.get("created_at"))
        kwargs["last_modified_at"] = _parse_dt(data.get("last_modified_at"))
        return cls(**kwargs)

    def save(self, path: Optional[Union[str, Path]] = None) -> str:
        """Save the project as JSON. Defaults to src/data/projects/<name>.json."""
        if path is None:
            target = PROJECTS_DIR / f"{safe_filename(self.name)}{PROJECT_SUFFIX}"
        else:
            target = _resolve_project_path(path)
        self.last_modified_at = datetime.now()
        self.file_path = str(target.resolve())
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        return str(target)

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Project":
        target = _resolve_project_path(path)
        if not target.exists():
            raise FileNotFoundError(f"project file not found: {target}")
        with target.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        project = cls.from_dict(data)
        project.file_path = str(target.resolve())
        return project


def list_saved_projects() -> List[Path]:
    """Return all project JSON files stored under src/data/projects/."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(PROJECTS_DIR.glob(f"*{PROJECT_SUFFIX}"))
