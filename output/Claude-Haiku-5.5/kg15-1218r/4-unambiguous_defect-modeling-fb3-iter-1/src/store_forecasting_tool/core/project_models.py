"""Project data model for the store forecasting tool."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Keyword arguments accepted by Project(...)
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

# Adjustable forecasting parameters (not constructor arguments)
EXTRA_FIELDS = (
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

META_FIELDS = ("project_id", "created_at", "last_saved_at")


class Project:
    """A store project: geographic, category, cost and investment inputs.

    ``categories`` maps a category name to its share of sales (ratio, 0..1).
    ``area`` is the region. Monetary values are in CNY; ratios are fractions
    (e.g. 0.15 == 15%).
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
        self.project_id: str = str(uuid.uuid4())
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

        # Adjustable forecast parameters
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

        # Metadata
        self.created_at: str = datetime.now().isoformat(timespec="seconds")
        self.last_saved_at: Any = None
        self.file_path: Any = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {}
        for field in CONSTRUCTOR_FIELDS:
            data[field] = getattr(self, field)
        data["categories"] = dict(self.categories)
        for field in EXTRA_FIELDS:
            data[field] = getattr(self, field)
        for field in META_FIELDS:
            data[field] = getattr(self, field)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        missing = [field for field in CONSTRUCTOR_FIELDS if field not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        project = cls(**{field: data[field] for field in CONSTRUCTOR_FIELDS})
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.price_elasticity = float(
            data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY)
        )
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        project.project_id = str(data.get("project_id") or project.project_id)
        project.created_at = data.get("created_at") or project.created_at
        project.last_saved_at = data.get("last_saved_at")
        return project

    def clone(self, **changes: Any) -> "Project":
        """Return a copy of this project with some attributes replaced."""
        allowed = set(CONSTRUCTOR_FIELDS) | set(EXTRA_FIELDS)
        unknown = [key for key in changes if key not in allowed]
        if unknown:
            raise KeyError(f"Unknown project attributes: {', '.join(unknown)}")
        data = self.to_dict()
        data.update(changes)
        return Project.from_dict(data)

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
