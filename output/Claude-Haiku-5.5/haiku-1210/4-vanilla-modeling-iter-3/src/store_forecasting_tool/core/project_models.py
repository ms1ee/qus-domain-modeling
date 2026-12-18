"""Domain model for a satellite store project."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .config import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_ELASTICITY_COEFFICIENT,
    DEFAULT_SUBSIDY_RATE,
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

NUMERIC_FIELDS = tuple(
    field for field in CONSTRUCTOR_FIELDS
    if field not in ("name", "city", "area", "business_circle_type", "categories")
)


def _now() -> datetime:
    return datetime.now().replace(microsecond=0)


def _parse_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


class Project:
    """A satellite store project: geography, categories, cost parameters and forecast settings.

    Attributes ``subsidy_rate``, ``elasticity_coefficient`` and ``category_influence``
    are forecasting settings that can be adjusted after construction.
    """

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
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories = {str(key).strip(): float(value) for key, value in dict(categories).items()}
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

        self.file_path = ""
        now = _now()
        self.created_at = now
        self.last_modified_at = now

        self.subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.elasticity_coefficient = DEFAULT_ELASTICITY_COEFFICIENT
        self.category_influence = DEFAULT_CATEGORY_INFLUENCE

    def touch(self) -> None:
        """Update the last modified timestamp."""
        self.last_modified_at = _now()

    def to_dict(self) -> dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        return {
            "name": self.name,
            "city": self.city,
            "area": self.area,
            "business_circle_type": self.business_circle_type,
            "longitude": self.longitude,
            "latitude": self.latitude,
            "categories": dict(self.categories),
            "avg_item_price": self.avg_item_price,
            "daily_customers": self.daily_customers,
            "conversion_rate": self.conversion_rate,
            "ingredient_cost_ratio": self.ingredient_cost_ratio,
            "packaging_cost_ratio": self.packaging_cost_ratio,
            "monthly_rent": self.monthly_rent,
            "monthly_labor_cost": self.monthly_labor_cost,
            "monthly_marketing_cost": self.monthly_marketing_cost,
            "commission_rate": self.commission_rate,
            "platform_fee_rate": self.platform_fee_rate,
            "initial_investment": self.initial_investment,
            "subsidy_rate": self.subsidy_rate,
            "elasticity_coefficient": self.elasticity_coefficient,
            "category_influence": self.category_influence,
            "created_at": self.created_at.isoformat(timespec="seconds"),
            "last_modified_at": self.last_modified_at.isoformat(timespec="seconds"),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by ``to_dict``."""
        kwargs = {field: data[field] for field in CONSTRUCTOR_FIELDS}
        project = cls(**kwargs)
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.elasticity_coefficient = float(
            data.get("elasticity_coefficient", DEFAULT_ELASTICITY_COEFFICIENT)
        )
        project.category_influence = float(data.get("category_influence", DEFAULT_CATEGORY_INFLUENCE))
        created = _parse_datetime(data.get("created_at"))
        modified = _parse_datetime(data.get("last_modified_at"))
        if created is not None:
            project.created_at = created
        if modified is not None:
            project.last_modified_at = modified
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
