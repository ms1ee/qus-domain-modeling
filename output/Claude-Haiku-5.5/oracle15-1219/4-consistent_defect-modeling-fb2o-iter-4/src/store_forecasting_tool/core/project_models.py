"""Project data model and JSON persistence for the store forecasting tool."""

from __future__ import annotations

import copy
import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# <task root>/src
SRC_DIR: Path = Path(__file__).resolve().parents[2]
PROJECTS_DIR: Path = SRC_DIR / "data" / "projects"

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Input parameters in the fixed order in which they are entered by the user.
PARAMETER_FIELDS: Tuple[str, ...] = (
    "name",
    "city",
    "area",
    "business_circle_type",
    "longitude",
    "latitude",
    "categories",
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

# Adjustable operational variables that are not part of the entry form.
ADJUSTABLE_FIELDS: Tuple[str, ...] = (
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


class Project:
    """A store business project: geography, categories, and key cost parameters."""

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: Dict[str, float],
        avg_item_price: float,
        daily_customers: float,
        conversion_rate: float,
        ingredient_cost_ratio: float,
        packaging_cost_ratio: float,
        monthly_rent: float,
        monthly_labor_cost: float,
        monthly_marketing_cost: float,
        commission_rate: float,
        platform_fee_rate: float,
        initial_investment: float,
    ) -> None:
        self.id: str = uuid.uuid4().hex
        self.name: str = str(name).strip()
        self.city: str = str(city).strip()
        self.area: str = str(area).strip()
        self.business_circle_type: str = str(business_circle_type).strip()
        self.longitude: float = float(longitude)
        self.latitude: float = float(latitude)
        self.categories: Dict[str, float] = {
            str(key).strip(): float(value) for key, value in dict(categories).items()
        }
        self.avg_item_price: float = float(avg_item_price)
        self.daily_customers: float = float(daily_customers)
        self.conversion_rate: float = float(conversion_rate)
        self.ingredient_cost_ratio: float = float(ingredient_cost_ratio)
        self.packaging_cost_ratio: float = float(packaging_cost_ratio)
        self.monthly_rent: float = float(monthly_rent)
        self.monthly_labor_cost: float = float(monthly_labor_cost)
        self.monthly_marketing_cost: float = float(monthly_marketing_cost)
        self.commission_rate: float = float(commission_rate)
        self.platform_fee_rate: float = float(platform_fee_rate)
        self.initial_investment: float = float(initial_investment)

        # Adjustable variables (defaults from the PRD).
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
        # Optional per-category overrides (defaults 1.0 when absent).
        self.category_influences: Dict[str, float] = {}
        self.category_price_index: Dict[str, float] = {}

        self.created_at: datetime = datetime.now()
        self.last_saved_at: Optional[datetime] = None
        self.file_path: Optional[str] = None

    def parameter_values(self) -> Dict[str, Any]:
        """Return the entry-form parameters in their fixed input order."""
        return {field_name: getattr(self, field_name) for field_name in PARAMETER_FIELDS}

    def copy_with(self, **changes: Any) -> "Project":
        """Return an independent copy of the project with some attributes changed."""
        clone = copy.copy(self)
        clone.categories = dict(self.categories)
        clone.category_influences = dict(self.category_influences)
        clone.category_price_index = dict(self.category_price_index)
        for key, value in changes.items():
            if not hasattr(self, key):
                raise AttributeError(f"Project has no attribute '{key}'.")
            setattr(clone, key, value)
        return clone

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {"id": self.id}
        for field_name in PARAMETER_FIELDS:
            value = getattr(self, field_name)
            data[field_name] = dict(value) if field_name == "categories" else value
        for field_name in ADJUSTABLE_FIELDS:
            data[field_name] = getattr(self, field_name)
        data["category_influences"] = dict(self.category_influences)
        data["category_price_index"] = dict(self.category_price_index)
        data["created_at"] = self.created_at.isoformat()
        data["last_saved_at"] = self.last_saved_at.isoformat() if self.last_saved_at else None
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        kwargs: Dict[str, Any] = {}
        for field_name in PARAMETER_FIELDS:
            if field_name not in data:
                raise ValueError(f"Project file is missing field '{field_name}'.")
            kwargs[field_name] = data[field_name]
        project = cls(**kwargs)
        if data.get("id"):
            project.id = str(data["id"])
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        project.category_influences = {
            str(k): float(v) for k, v in dict(data.get("category_influences", {})).items()
        }
        project.category_price_index = {
            str(k): float(v) for k, v in dict(data.get("category_price_index", {})).items()
        }
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(data["created_at"])
        if data.get("last_saved_at"):
            project.last_saved_at = datetime.fromisoformat(data["last_saved_at"])
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r})"


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip())
    return stem or "project"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON under the projects directory and return the file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_file_stem(project.name)}.json"
    project.last_saved_at = datetime.now()
    project.file_path = str(path)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path: "Path | str") -> Project:
    """Load a project from a JSON file (absolute, relative to cwd, or inside the projects dir)."""
    file_path = Path(path)
    if not file_path.exists() and not file_path.is_absolute():
        candidate = PROJECTS_DIR / file_path
        if candidate.exists():
            file_path = candidate
    if not file_path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with file_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_project_files(directory: Optional[Path] = None) -> List[Path]:
    """List the JSON project files available in the projects directory."""
    target = Path(directory) if directory else PROJECTS_DIR
    if not target.exists():
        return []
    return sorted(target.glob("*.json"))
