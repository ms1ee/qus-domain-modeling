"""Project data model for the store forecasting tool."""

from __future__ import annotations

import copy
import uuid
from datetime import datetime
from typing import Any, Dict, Mapping, Optional

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Parameters entered by the user, in the fixed input order.
INPUT_FIELDS = (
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

RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


def to_fraction(value: float) -> float:
    """Convert a rate given either as a fraction (0.3) or a percentage (30) to a fraction."""
    number = float(value)
    if number > 1.0:
        return number / 100.0
    return number


class Project:
    """A chain store project: geography, location, categories, costs and adjustable parameters."""

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: Mapping[str, float],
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
        self.project_id: str = str(uuid.uuid4())
        self.name: str = str(name)
        self.city: str = str(city)
        self.area: str = str(area)
        self.business_circle_type: str = str(business_circle_type)
        self.longitude: float = float(longitude)
        self.latitude: float = float(latitude)
        self.categories: Dict[str, float] = {
            str(key): to_fraction(value) for key, value in dict(categories).items()
        }
        self.avg_item_price: float = float(avg_item_price)
        self.daily_customers: float = float(daily_customers)
        self.conversion_rate: float = to_fraction(conversion_rate)
        self.ingredient_cost_ratio: float = to_fraction(ingredient_cost_ratio)
        self.packaging_cost_ratio: float = to_fraction(packaging_cost_ratio)
        self.monthly_rent: float = float(monthly_rent)
        self.monthly_labor_cost: float = float(monthly_labor_cost)
        self.monthly_marketing_cost: float = float(monthly_marketing_cost)
        self.commission_rate: float = to_fraction(commission_rate)
        self.platform_fee_rate: float = to_fraction(platform_fee_rate)
        self.initial_investment: float = float(initial_investment)

        # Adjustable forecasting parameters (not part of the constructor signature).
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

        # Bookkeeping attributes.
        self.created_at: datetime = datetime.now()
        self.saved_at: Optional[datetime] = None
        self.file_path: Optional[str] = None

    def clone_with(self, **changes: Any) -> "Project":
        """Return a shallow copy of the project with some attributes replaced."""
        new_project = copy.copy(self)
        for key, value in changes.items():
            if not hasattr(new_project, key):
                raise AttributeError(f"Project has no attribute '{key}'")
            setattr(new_project, key, value)
        return new_project

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {"project_id": self.project_id}
        for field in INPUT_FIELDS:
            value = getattr(self, field)
            if field == "categories":
                value = dict(value)
            data[field] = value
        data["platform_subsidy_rate"] = self.platform_subsidy_rate
        data["price_elasticity"] = self.price_elasticity
        data["category_influence_factor"] = self.category_influence_factor
        data["created_at"] = self.created_at.isoformat() if self.created_at else None
        data["saved_at"] = self.saved_at.isoformat() if self.saved_at else None
        data["file_path"] = self.file_path
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        kwargs = {field: data[field] for field in INPUT_FIELDS}
        project = cls(**kwargs)
        project.project_id = str(data.get("project_id", project.project_id))
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(data["created_at"])
        if data.get("saved_at"):
            project.saved_at = datetime.fromisoformat(data["saved_at"])
        project.file_path = data.get("file_path")
        project.platform_subsidy_rate = float(
            data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
        )
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        return project
