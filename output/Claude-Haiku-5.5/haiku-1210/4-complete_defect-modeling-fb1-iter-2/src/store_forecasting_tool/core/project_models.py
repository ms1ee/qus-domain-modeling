"""Domain model for a chain-restaurant store project."""

from __future__ import annotations

import copy
from datetime import datetime
from typing import Any, Dict, Optional

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

NUMERIC_FIELDS = (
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
    """A store project holding location, category mix and cost parameters.

    Ratio-type parameters (conversion_rate, cost ratios, commission and platform
    fee rates) are stored as fractions, e.g. 0.25 means 25%.
    ``categories`` maps a category name to its proportion of sales.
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
        self.categories: Dict[str, float] = {str(k): float(v) for k, v in dict(categories).items()}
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

        self.file_path: Optional[str] = None
        self.created_at: datetime = datetime.now()
        self.last_saved_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {key: getattr(self, key) for key in TEXT_FIELDS}
        data["categories"] = dict(self.categories)
        for key in NUMERIC_FIELDS:
            data[key] = float(getattr(self, key))
        data["created_at"] = self.created_at.isoformat()
        data["last_saved_at"] = self.last_saved_at.isoformat() if self.last_saved_at else None
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        kwargs: Dict[str, Any] = {key: data[key] for key in TEXT_FIELDS}
        kwargs["categories"] = data["categories"]
        for key in NUMERIC_FIELDS:
            kwargs[key] = data[key]
        project = cls(**kwargs)
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(data["created_at"])
        if data.get("last_saved_at"):
            project.last_saved_at = datetime.fromisoformat(data["last_saved_at"])
        return project

    def copy_with(self, **overrides: Any) -> "Project":
        """Return a deep copy of this project with some attributes replaced."""
        clone = copy.deepcopy(self)
        for key, value in overrides.items():
            if not hasattr(clone, key):
                raise AttributeError(f"Project has no attribute '{key}'")
            setattr(clone, key, value)
        return clone

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
