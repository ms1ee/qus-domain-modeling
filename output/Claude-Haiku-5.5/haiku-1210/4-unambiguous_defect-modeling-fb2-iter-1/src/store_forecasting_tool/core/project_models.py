"""Store project data model with JSON serialisation helpers."""

from __future__ import annotations

import copy
from datetime import datetime
from typing import Any, Dict, Optional

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Fields accepted by the Project constructor (order matches the interface).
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

# Adjustable simulation parameters that have defaults and are stored with the project.
ADJUSTABLE_FIELDS = (
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)


class Project:
    """A chain store planning project.

    ``categories`` maps category name to its proportion (ratio, 0-1) of sales
    composition. ``city``, ``area`` (the region) and ``business_circle_type``
    are free text values.
    """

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
        self.name = str(name)
        self.city = str(city)
        self.area = str(area)
        self.business_circle_type = str(business_circle_type)
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: Dict[str, float] = {
            str(key): float(value) for key, value in dict(categories).items()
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

        # Forecast simulation parameters with defaults from the PRD.
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity_coefficient: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

        self.file_path: Optional[str] = None
        now = datetime.now()
        self.created_at: datetime = now
        self.last_modified_at: datetime = now

    def touch(self) -> None:
        """Update the last modification timestamp."""
        self.last_modified_at = datetime.now()

    def copy(self) -> "Project":
        """Return an independent deep copy of this project."""
        return copy.deepcopy(self)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the project into a JSON-compatible dictionary."""
        data: Dict[str, Any] = {field: getattr(self, field) for field in CONSTRUCTOR_FIELDS}
        data["categories"] = dict(self.categories)
        for field in ADJUSTABLE_FIELDS:
            data[field] = float(getattr(self, field))
        data["created_at"] = self.created_at.isoformat()
        data["last_modified_at"] = self.last_modified_at.isoformat()
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        kwargs = {field: data[field] for field in CONSTRUCTOR_FIELDS}
        project = cls(**kwargs)
        for field in ADJUSTABLE_FIELDS:
            if field in data:
                setattr(project, field, float(data[field]))
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("last_modified_at"):
            project.last_modified_at = datetime.fromisoformat(str(data["last_modified_at"]))
        return project

    def __repr__(self) -> str:
        return (
            f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r}, "
            f"business_circle_type={self.business_circle_type!r})"
        )
