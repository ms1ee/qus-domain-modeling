"""Domain model for a satellite (chain) store project."""

from __future__ import annotations

import copy
import uuid
from datetime import datetime
from typing import Any, Dict, Mapping, Optional

from .config import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
)

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

CONSTRUCTOR_NUMERIC_FIELDS = (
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

SIMULATION_FIELDS = (
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


class Project:
    """A store planning project holding all input parameters.

    ``categories`` maps category name to its proportion (three-level composition).
    Simulation parameters (subsidy rate, price elasticity, category influence
    factor) have defaults and can be adjusted after construction.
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
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: Dict[str, float] = {
            str(key).strip(): float(value) for key, value in dict(categories).items()
        }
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

        # Metadata
        self.project_id: str = uuid.uuid4().hex
        self.file_path: str = ""
        self.created_at: datetime = datetime.now()
        self.last_saved_at: Optional[datetime] = None

        # Simulation parameters
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    def copy_with(self, **changes: Any) -> "Project":
        """Return a deep copy of this project with the given attributes replaced."""
        clone = copy.deepcopy(self)
        for key, value in changes.items():
            if not hasattr(clone, key):
                raise AttributeError(f"Unknown project attribute: {key}")
            setattr(clone, key, value)
        return clone

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {
            "id": self.project_id,
            "name": self.name,
            "city": self.city,
            "area": self.area,
            "business_circle_type": self.business_circle_type,
        }
        for field_name in CONSTRUCTOR_NUMERIC_FIELDS:
            data[field_name] = getattr(self, field_name)
        data["categories"] = dict(self.categories)
        for field_name in SIMULATION_FIELDS:
            data[field_name] = getattr(self, field_name)
        data["file_path"] = self.file_path
        data["created_at"] = self.created_at.isoformat()
        data["last_saved_at"] = self.last_saved_at.isoformat() if self.last_saved_at else None
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        kwargs: Dict[str, Any] = {
            "name": data["name"],
            "city": data.get("city", ""),
            "area": data.get("area", ""),
            "business_circle_type": data.get("business_circle_type", ""),
            "categories": data.get("categories", {}),
        }
        for field_name in CONSTRUCTOR_NUMERIC_FIELDS:
            kwargs[field_name] = data[field_name]
        project = cls(**kwargs)
        if data.get("id"):
            project.project_id = str(data["id"])
        for field_name in SIMULATION_FIELDS:
            if field_name in data:
                setattr(project, field_name, float(data[field_name]))
        project.file_path = str(data.get("file_path", ""))
        created = data.get("created_at")
        if created:
            project.created_at = datetime.fromisoformat(created)
        saved = data.get("last_saved_at")
        if saved:
            project.last_saved_at = datetime.fromisoformat(saved)
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
