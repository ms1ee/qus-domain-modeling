"""Project data model with JSON persistence.

A Project describes one candidate store: its geography, categories, unit economics,
cost parameters and investment. Projects are stored as JSON files under
``src/data/projects/``.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PROJECTS_DIR = DATA_DIR / "projects"

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

CONSTRUCTOR_FIELDS = (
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


def _safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_")
    return stem or "project"


class Project:
    """A store project: location, categories, cost parameters and investment."""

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
    ) -> None:
        self.project_id: str = uuid.uuid4().hex[:12]
        self.name: str = str(name).strip()
        self.city: str = str(city).strip()
        self.area: str = str(area).strip()
        self.business_circle_type: str = str(business_circle_type).strip()
        self.longitude: float = float(longitude)
        self.latitude: float = float(latitude)
        self.categories: dict[str, float] = {
            str(key).strip(): float(value) for key, value in (categories or {}).items()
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

        # Adjustable simulation parameters (with defaults from the PRD).
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

        now = datetime.now()
        self.created_at: datetime = now
        self.last_modified_at: datetime = now
        self.file_path: str | None = None

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"

    def touch(self) -> None:
        """Update the last-modified timestamp."""
        self.last_modified_at = datetime.now()

    def to_dict(self) -> dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: dict[str, Any] = {
            "project_id": self.project_id,
            "created_at": self.created_at.isoformat(timespec="seconds"),
            "last_modified_at": self.last_modified_at.isoformat(timespec="seconds"),
        }
        for field_name in CONSTRUCTOR_FIELDS:
            value = getattr(self, field_name)
            data[field_name] = dict(value) if field_name == "categories" else value
        data["subsidy_rate"] = self.subsidy_rate
        data["price_elasticity"] = self.price_elasticity
        data["category_influence_factor"] = self.category_influence_factor
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        missing = [field_name for field_name in CONSTRUCTOR_FIELDS if field_name not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs = {field_name: data[field_name] for field_name in CONSTRUCTOR_FIELDS}
        project = cls(**kwargs)
        if data.get("project_id"):
            project.project_id = str(data["project_id"])
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("last_modified_at"):
            project.last_modified_at = datetime.fromisoformat(str(data["last_modified_at"]))
        return project

    def save(self, path: str | Path | None = None) -> Path:
        """Save the project as JSON.

        When ``path`` is omitted the file is written to ``src/data/projects/<name>.json``.
        Returns the path of the written file.
        """
        if path is None:
            target = PROJECTS_DIR / f"{_safe_file_stem(self.name)}.json"
        else:
            target = Path(path)
            if not target.is_absolute() and target.parent == Path("."):
                target = PROJECTS_DIR / target
        target.parent.mkdir(parents=True, exist_ok=True)
        self.touch()
        with target.open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        self.file_path = str(target)
        return target

    @classmethod
    def load(cls, path: str | Path) -> "Project":
        """Load a project from a JSON file (absolute, relative or inside the projects directory)."""
        source = Path(path)
        if not source.exists() and not source.is_absolute():
            source = PROJECTS_DIR / source
        if not source.exists():
            raise FileNotFoundError(f"Project file not found: {source}")
        with source.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        project = cls.from_dict(data)
        project.file_path = str(source)
        return project


def list_project_files() -> list[Path]:
    """Return all JSON project files stored in the projects directory."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
