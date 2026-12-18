"""Project data model for a satellite store."""
from __future__ import annotations

from typing import Any, Dict

from .constants import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
)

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

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

NUMERIC_FIELDS = tuple(f for f in CONSTRUCTOR_FIELDS if f not in TEXT_FIELDS + ("categories",))

SIMULATION_FIELDS = ("platform_subsidy_rate", "price_elasticity", "category_influence_factor")


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse text such as 'main:0.5,side:0.3,drink:0.2' into a category ratio dict.

    Entries may be separated by ',', ';' or '|'. Raises ValueError on bad input.
    """
    categories: Dict[str, float] = {}
    normalized = str(text).replace(";", ",").replace("|", ",")
    for part in normalized.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, value = part.rsplit(":", 1)
        elif "=" in part:
            name, value = part.rsplit("=", 1)
        else:
            raise ValueError(f"Invalid category entry '{part}', expected name:ratio")
        name = name.strip()
        if not name:
            raise ValueError(f"Category name missing in '{part}'")
        try:
            ratio = float(value.strip())
        except ValueError as exc:
            raise ValueError(f"Category ratio is not a number in '{part}'") from exc
        if ratio < 0:
            raise ValueError(f"Category ratio must be non-negative in '{part}'")
        categories[name] = ratio
    if not categories:
        raise ValueError("At least one category is required")
    return categories


class Project:
    """A satellite store project: location, categories, costs and simulation settings."""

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
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories = {str(k): float(v) for k, v in dict(categories).items()}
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
        # Simulation parameters (adjustable, persisted with the project)
        self.platform_subsidy_rate = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        for field in CONSTRUCTOR_FIELDS:
            data[field] = getattr(self, field)
        for field in SIMULATION_FIELDS:
            data[field] = getattr(self, field)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        missing = [f for f in CONSTRUCTOR_FIELDS if f not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs = {f: data[f] for f in CONSTRUCTOR_FIELDS}
        project = cls(**kwargs)
        for field in SIMULATION_FIELDS:
            if field in data and data[field] is not None:
                setattr(project, field, float(data[field]))
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
