"""Project data model with JSON persistence."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"

SIMULATION_ATTRIBUTES = ("subsidy_rate", "price_elasticity", "category_influence")
SIMULATION_DEFAULTS = {
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence": 1.0,
}
TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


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

    def get_simulation_params(self) -> Dict[str, float]:
        """Return simulation parameters (subsidy, elasticity, category influence)."""
        return {
            key: float(getattr(self, key, SIMULATION_DEFAULTS[key]))
            for key in SIMULATION_ATTRIBUTES
        }

    def set_simulation_params(self, **params: float) -> None:
        """Set simulation parameters; unknown keys raise KeyError."""
        for key, value in params.items():
            if key not in SIMULATION_ATTRIBUTES:
                raise KeyError(f"Unknown simulation parameter: {key}")
            setattr(self, key, float(value))

    def normalized_categories(self) -> Dict[str, float]:
        """Return category ratios normalized to sum to 1."""
        cleaned = {str(k): max(0.0, float(v)) for k, v in (self.categories or {}).items()}
        total = sum(cleaned.values())
        if total <= 0:
            return {}
        return {k: v / total for k, v in cleaned.items()}

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        sim = {key: getattr(self, key) for key in SIMULATION_ATTRIBUTES if key in self.__dict__}
        if sim:
            data["simulation"] = sim
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        names = [f.name for f in fields(cls)]
        missing = [n for n in names if n not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs: Dict[str, Any] = {}
        for name in names:
            value = data[name]
            if name == "categories":
                kwargs[name] = {str(k): float(v) for k, v in dict(value).items()}
            elif name in TEXT_FIELDS:
                kwargs[name] = str(value)
            else:
                kwargs[name] = float(value)
        project = cls(**kwargs)
        for key, value in dict(data.get("simulation", {})).items():
            if key in SIMULATION_ATTRIBUTES:
                setattr(project, key, float(value))
        return project


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", str(name).strip())
    return stem.strip("_") or "project"


def project_file_path(name: str, directory: Optional[Union[str, Path]] = None) -> Path:
    base = Path(directory) if directory else PROJECTS_DIR
    return base / f"{_safe_stem(name)}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON under src/data/projects/ and return the file path."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by name (from the projects directory) or by JSON file path."""
    candidate = Path(str(name_or_path))
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path))
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names (file stems) of saved projects."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(p.stem for p in base.glob("*.json"))
