"""Project data model and JSON project file persistence."""

from __future__ import annotations

import json
import re
from dataclasses import MISSING, asdict, dataclass, fields
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

_NUMERIC_FIELDS = (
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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


@dataclass
class Project:
    """A single chain-store project with all business inputs.

    ``categories`` maps category name -> share of sales (fractions summing to 1).
    Rate fields are expressed as decimal fractions (e.g. 0.30 = 30%).
    """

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
    platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        self.categories = {
            str(key).strip(): float(value) for key, value in dict(self.categories).items()
        }
        for field_name in _NUMERIC_FIELDS:
            setattr(self, field_name, float(getattr(self, field_name)))

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        filtered = {key: value for key, value in data.items() if key in known}
        missing: List[str] = []
        for f in fields(cls):
            has_default = f.default is not MISSING or f.default_factory is not MISSING  # type: ignore[misc]
            if not has_default and f.name not in filtered:
                missing.append(f.name)
        if missing:
            raise ValueError(f"Project data is missing required fields: {', '.join(missing)}")
        return cls(**filtered)


def _project_file_path(name: str, directory: Optional[Union[str, Path]] = None) -> Path:
    base = Path(directory) if directory is not None else PROJECTS_DIR
    safe_name = re.sub(r"[^\w\-]+", "_", name.strip()) or "project"
    return base / f"{safe_name}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON under ``src/data/projects/`` (or ``directory``)."""
    path = _project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path], directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project from a JSON file path or from a project name in the projects directory."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    candidate = Path(name_or_path)
    if not candidate.is_file():
        text = str(name_or_path)
        candidate = base / text if text.endswith(".json") else base / f"{text}.json"
    if not candidate.is_file():
        raise FileNotFoundError(f"Project file not found: {name_or_path}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_project_files(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names (file stems) of all saved projects."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    if not base.is_dir():
        return []
    return sorted(path.stem for path in base.glob("*.json"))
