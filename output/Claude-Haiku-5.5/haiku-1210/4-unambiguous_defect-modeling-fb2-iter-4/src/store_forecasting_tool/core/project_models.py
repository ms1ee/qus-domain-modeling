"""Data model for a satellite store planning project."""

from __future__ import annotations

import copy
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

# Default tiered ingredient discounts: (monthly revenue threshold, discount rate)
DEFAULT_COST_TIERS: List[Tuple[float, float]] = [(100000.0, 0.05), (200000.0, 0.08)]

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5

# Fields accepted by the Project constructor (keyword arguments).
BASE_PROJECT_FIELDS: Tuple[str, ...] = (
    "name",
    "city",
    "area",
    "business_circle_type",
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

# Scalar attributes that have defaults and may be adjusted after creation.
EXTENDED_SCALAR_FIELDS: Tuple[str, ...] = (
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)


class Project:
    """A satellite store project containing location, category, cost and forecast inputs.

    ``categories`` maps a category name to its proportion of sales (0..1).
    """

    def __init__(
        self,
        *,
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

        # Adjustable forecast / cost parameters with defaults.
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity_coefficient: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = 1.0
        self.category_influence_factors: Dict[str, float] = {}
        self.category_price_factors: Dict[str, float] = {}
        self.cost_tiers: List[Tuple[float, float]] = [(float(t), float(d)) for t, d in DEFAULT_COST_TIERS]

        # Project bookkeeping.
        self.file_path: str = ""
        self.created_at: datetime = datetime.now()
        self.last_saved_at: Optional[datetime] = None

    # ------------------------------------------------------------------ helpers
    def copy(self) -> "Project":
        """Return an independent deep copy of this project."""
        return copy.deepcopy(self)

    def category_names(self) -> List[str]:
        return list(self.categories.keys())

    # ---------------------------------------------------------- serialization
    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {field: getattr(self, field) for field in BASE_PROJECT_FIELDS}
        data["categories"] = dict(self.categories)
        for field in EXTENDED_SCALAR_FIELDS:
            data[field] = float(getattr(self, field))
        data["category_influence_factors"] = dict(self.category_influence_factors)
        data["category_price_factors"] = dict(self.category_price_factors)
        data["cost_tiers"] = [[float(t), float(d)] for t, d in self.cost_tiers]
        data["created_at"] = self.created_at.isoformat(timespec="seconds")
        data["last_saved_at"] = (
            self.last_saved_at.isoformat(timespec="seconds") if self.last_saved_at else None
        )
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        kwargs = {field: data[field] for field in BASE_PROJECT_FIELDS}
        kwargs["categories"] = data["categories"]
        project = cls(**kwargs)
        for field in EXTENDED_SCALAR_FIELDS:
            if data.get(field) is not None:
                setattr(project, field, float(data[field]))
        if data.get("category_influence_factors") is not None:
            project.category_influence_factors = {
                str(k): float(v) for k, v in data["category_influence_factors"].items()
            }
        if data.get("category_price_factors") is not None:
            project.category_price_factors = {
                str(k): float(v) for k, v in data["category_price_factors"].items()
            }
        if data.get("cost_tiers") is not None:
            project.cost_tiers = [(float(t), float(d)) for t, d in data["cost_tiers"]]
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(data["created_at"])
        if data.get("last_saved_at"):
            project.last_saved_at = datetime.fromisoformat(data["last_saved_at"])
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
