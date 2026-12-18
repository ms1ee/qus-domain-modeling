"""Domain model for a satellite store project."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Union

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

INIT_FIELDS = (
    "name", "city", "area", "business_circle_type", "longitude", "latitude",
    "categories", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent",
    "monthly_labor_cost", "monthly_marketing_cost", "commission_rate",
    "platform_fee_rate", "initial_investment",
)


class Project:
    """Business profile and key cost parameters of one satellite store."""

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
        self.id: str = str(uuid.uuid4())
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

        # Forecasting parameters (adjustable from the CLI).
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence: Dict[str, float] = {
            k: DEFAULT_CATEGORY_INFLUENCE for k in self.categories
        }

        # Project metadata.
        self.file_path: Optional[str] = None
        self.created_at: datetime = datetime.now()
        self.last_saved_at: Optional[datetime] = None

    @property
    def region(self) -> str:
        """Region (alias of area)."""
        return self.area

    def set_category_influence(self, category: str, factor: float) -> None:
        """Set the influence factor of a category (default 1.0)."""
        self.category_influence[str(category)] = float(factor)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {key: getattr(self, key) for key in INIT_FIELDS}
        data.update(
            {
                "id": self.id,
                "subsidy_rate": self.subsidy_rate,
                "price_elasticity": self.price_elasticity,
                "category_influence": dict(self.category_influence),
                "file_path": self.file_path,
                "created_at": self.created_at.isoformat(timespec="seconds"),
                "last_saved_at": self.last_saved_at.isoformat(timespec="seconds")
                if self.last_saved_at else None,
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        kwargs = {key: data[key] for key in INIT_FIELDS}
        project = cls(**kwargs)
        if data.get("id"):
            project.id = str(data["id"])
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        influence = {str(k): float(v) for k, v in dict(data.get("category_influence", {})).items()}
        for category in project.categories:
            influence.setdefault(category, DEFAULT_CATEGORY_INFLUENCE)
        project.category_influence = influence
        project.file_path = data.get("file_path")
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("last_saved_at"):
            project.last_saved_at = datetime.fromisoformat(str(data["last_saved_at"]))
        return project

    def save_json(self, path: Optional[Union[str, Path]] = None) -> Path:
        """Save the project as JSON to ``path`` (or the previously used file path)."""
        if path is not None:
            target = Path(path)
        elif self.file_path:
            target = Path(self.file_path)
        else:
            raise ValueError("No file path given for saving the project.")
        target.parent.mkdir(parents=True, exist_ok=True)
        self.file_path = str(target)
        self.last_saved_at = datetime.now()
        with target.open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        return target

    @classmethod
    def load_json(cls, path: Union[str, Path]) -> "Project":
        """Load a project from a JSON file."""
        source = Path(path)
        if not source.exists():
            raise FileNotFoundError(f"Project file not found: {source}")
        with source.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        project = cls.from_dict(data)
        project.file_path = str(source)
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
