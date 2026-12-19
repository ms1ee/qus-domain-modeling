"""Project data model and JSON persistence."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from .validation import check_project

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Fields in the order they are entered (constructor order).
PROJECT_FIELDS = (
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

OPTIONAL_FIELDS = (
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

STRING_FIELDS = ("name", "city", "area", "business_circle_type")
NUMERIC_FIELDS = tuple(
    f for f in PROJECT_FIELDS if f not in STRING_FIELDS and f != "categories"
)


class Project:
    """A chain-store project: location, categories, costs and forecast parameters."""

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: dict[str, float],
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
        subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
        price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
        category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR,
        project_id: str | None = None,
        created_at: str | None = None,
        updated_at: str | None = None,
        file_path: str | None = None,
    ) -> None:
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories = {str(k).strip(): float(v) for k, v in dict(categories).items()}
        self.avg_item_price = float(avg_item_price)
        self.daily_customers = float(daily_customers)
        self.conversion_rate = float(conversion_rate)
        self.ingredient_cost_ratio = float(ingredient_cost_ratio)
        self.packaging_cost_ratio = float(packaging_cost_ratio)
        self.monthly_rent = float(monthly_rent)
        self.monthly_labor_cost = float(monthly_labor_cost)
        self.monthly_marketing_cost = float(monthly_marketing_cost)
        self.commission_rate = float(commission_rate)
        self.platform_fee_rate = float(platform_fee_rate)
        self.initial_investment = float(initial_investment)
        self.subsidy_rate = float(subsidy_rate)
        self.price_elasticity = float(price_elasticity)
        self.category_influence_factor = float(category_influence_factor)
        self.id = project_id or uuid.uuid4().hex
        now = datetime.now().isoformat(timespec="seconds")
        self.created_at = created_at or now
        self.updated_at = updated_at or now
        self.file_path = file_path

    def touch(self) -> None:
        """Update the modification timestamp."""
        self.updated_at = datetime.now().isoformat(timespec="seconds")

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {}
        for field in PROJECT_FIELDS + OPTIONAL_FIELDS:
            value = getattr(self, field)
            data[field] = dict(value) if field == "categories" else value
        data["id"] = self.id
        data["created_at"] = self.created_at
        data["updated_at"] = self.updated_at
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        missing = [f for f in PROJECT_FIELDS if f not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs: dict[str, Any] = {f: data[f] for f in PROJECT_FIELDS}
        for field in OPTIONAL_FIELDS:
            if field in data:
                kwargs[field] = data[field]
        return cls(
            **kwargs,
            project_id=data.get("id"),
            created_at=data.get("created_at"),
            updated_at=data.get("updated_at"),
        )

    def validate(self) -> dict[str, list[str]]:
        """Return {'errors': [...], 'warnings': [...]}."""
        return check_project(self)

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save the project as JSON. Returns the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    base = re.sub(r"[^\w\-]+", "_", project.name).strip("_") or project.id
    path = target_dir / f"{base}.json"
    project.touch()
    project.file_path = str(path)
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path: str | Path) -> Project:
    """Load a project from a JSON file."""
    file_path = Path(path)
    data = json.loads(file_path.read_text(encoding="utf-8"))
    project = Project.from_dict(data)
    project.file_path = str(file_path)
    return project


def list_project_files(directory: str | Path | None = None) -> list[Path]:
    """List JSON project files in the projects directory."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
