"""Project data model and JSON-based project file persistence."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

PACKAGE_DIR = Path(__file__).resolve().parents[1]          # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                               # src
PROJECTS_DIR = SRC_DIR / "data" / "projects"

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

PROJECT_NUMERIC_FIELDS = (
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


class Project:
    """A single store project: geography, categories, prices and cost parameters.

    Keyword-compatible constructor; ``categories`` maps category name to proportion.
    Adjustable forecast parameters (platform subsidy rate, price elasticity,
    category influence factor) are attributes with defaults 5%, 1.5 and 1.0.
    """

    def __init__(
        self,
        name,
        city,
        area,
        business_circle_type,
        longitude,
        latitude,
        categories,
        avg_item_price,
        daily_customers,
        conversion_rate,
        ingredient_cost_ratio,
        packaging_cost_ratio,
        monthly_rent,
        monthly_labor_cost,
        monthly_marketing_cost,
        commission_rate,
        platform_fee_rate,
        initial_investment,
    ):
        self.project_id: str = uuid.uuid4().hex
        self.created_at: datetime = datetime.now()
        self.file_path: Optional[str] = None

        self.name: str = str(name)
        self.city: str = str(city)
        self.area: str = str(area)
        self.business_circle_type: str = str(business_circle_type)
        self.longitude: float = float(longitude)
        self.latitude: float = float(latitude)
        self.categories: Dict[str, float] = {str(k): float(v) for k, v in dict(categories).items()}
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

        # Adjustable forecasting parameters (not part of the constructor signature).
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    # ------------------------------------------------------------------ dict/JSON
    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "project_id": self.project_id,
            "created_at": self.created_at.isoformat(timespec="seconds"),
            "name": self.name,
            "city": self.city,
            "area": self.area,
            "business_circle_type": self.business_circle_type,
            "categories": dict(self.categories),
        }
        for field in PROJECT_NUMERIC_FIELDS:
            data[field] = getattr(self, field)
        data["platform_subsidy_rate"] = self.platform_subsidy_rate
        data["price_elasticity"] = self.price_elasticity
        data["category_influence_factor"] = self.category_influence_factor
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        kwargs: Dict[str, Any] = {
            "name": str(data.get("name", "")),
            "city": str(data.get("city", "")),
            "area": str(data.get("area", "")),
            "business_circle_type": str(data.get("business_circle_type", "")),
            "categories": dict(data.get("categories", {}) or {}),
        }
        for field in PROJECT_NUMERIC_FIELDS:
            kwargs[field] = float(data.get(field, 0.0))
        project = cls(**kwargs)
        project.project_id = str(data.get("project_id", project.project_id))
        created = data.get("created_at")
        if created:
            try:
                project.created_at = datetime.fromisoformat(str(created))
            except ValueError:
                pass
        project.platform_subsidy_rate = float(
            data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR))
        return project

    # ------------------------------------------------------------ persistence
    def save(self, directory: Optional[Path] = None) -> Path:
        return save_project(self, directory)

    @classmethod
    def load(cls, path) -> "Project":
        return load_project(path)


def project_file_stem(name: str) -> str:
    """Return a filesystem-safe file stem derived from a store name."""
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return stem.strip("_") or "project"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON under ``src/data/projects/`` (or the given directory)."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{project_file_stem(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    project.file_path = str(path)
    return path


def load_project(path) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    with file_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_projects(directory: Optional[Path] = None) -> list:
    """List JSON project files in the projects directory."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
