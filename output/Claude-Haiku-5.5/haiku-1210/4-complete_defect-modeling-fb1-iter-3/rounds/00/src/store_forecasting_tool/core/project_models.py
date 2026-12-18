"""Project data model for the store business planning tool."""

from __future__ import annotations

import inspect
from datetime import datetime
from typing import Any, Optional

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# (daily order threshold, ingredient discount rate) - bulk purchasing tiers
DEFAULT_INGREDIENT_DISCOUNT_TIERS: list[tuple[float, float]] = [(50.0, 0.03), (80.0, 0.05)]
# (daily order threshold, delivery subsidy income per order) - platform threshold tiers
DEFAULT_DELIVERY_SUBSIDY_TIERS: list[tuple[float, float]] = [(60.0, 1.5)]


def _normalise_tiers(tiers: Any, default: list[tuple[float, float]]) -> list[tuple[float, float]]:
    source = default if tiers is None else tiers
    return sorted((float(item[0]), float(item[1])) for item in source)


def _parse_datetime(value: Any) -> Optional[datetime]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


class Project:
    """A store business planning project.

    ``categories`` maps category name to its proportion of sales (0-1).
    ``ingredient_discount_tiers`` is a list of (daily orders threshold, discount rate).
    ``delivery_subsidy_tiers`` is a list of (daily orders threshold, income per order).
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
        platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE,
        price_elasticity_coefficient: float = DEFAULT_PRICE_ELASTICITY,
        category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR,
        ingredient_discount_tiers: Optional[list[tuple[float, float]]] = None,
        delivery_subsidy_tiers: Optional[list[tuple[float, float]]] = None,
        file_path: str = "",
        created_at: Optional[datetime] = None,
        last_modified_at: Optional[datetime] = None,
    ) -> None:
        self.name = str(name)
        self.city = str(city)
        self.area = str(area)
        self.business_circle_type = str(business_circle_type)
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
        self.platform_subsidy_rate = float(platform_subsidy_rate)
        self.price_elasticity_coefficient = float(price_elasticity_coefficient)
        self.category_influence_factor = float(category_influence_factor)
        self.ingredient_discount_tiers = _normalise_tiers(
            ingredient_discount_tiers, DEFAULT_INGREDIENT_DISCOUNT_TIERS
        )
        self.delivery_subsidy_tiers = _normalise_tiers(
            delivery_subsidy_tiers, DEFAULT_DELIVERY_SUBSIDY_TIERS
        )
        self.file_path = str(file_path or "")
        self.created_at = created_at
        self.last_modified_at = last_modified_at

    def to_dict(self) -> dict[str, Any]:
        """Serialise the project into a JSON-compatible dictionary."""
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
            "platform_subsidy_rate": self.platform_subsidy_rate,
            "price_elasticity_coefficient": self.price_elasticity_coefficient,
            "category_influence_factor": self.category_influence_factor,
            "ingredient_discount_tiers": [list(t) for t in self.ingredient_discount_tiers],
            "delivery_subsidy_tiers": [list(t) for t in self.delivery_subsidy_tiers],
            "file_path": self.file_path,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_modified_at": self.last_modified_at.isoformat() if self.last_modified_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by ``to_dict``."""
        allowed = set(inspect.signature(cls.__init__).parameters) - {"self"}
        kwargs = {key: value for key, value in dict(data).items() if key in allowed}
        kwargs["created_at"] = _parse_datetime(kwargs.get("created_at"))
        kwargs["last_modified_at"] = _parse_datetime(kwargs.get("last_modified_at"))
        try:
            return cls(**kwargs)
        except TypeError as exc:
            raise ValueError(f"Invalid project data: {exc}") from exc

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"


def default_project(name: str = "New Store") -> Project:
    """Return a project populated with industry-typical default values."""
    return Project(
        name=name,
        city="Shanghai",
        area="Pudong",
        business_circle_type="commercial",
        longitude=121.54,
        latitude=31.22,
        categories={"staple": 0.4, "light_meal": 0.3, "beverage": 0.3},
        avg_item_price=40.0,
        daily_customers=800.0,
        conversion_rate=0.30,
        ingredient_cost_ratio=0.30,
        packaging_cost_ratio=0.04,
        monthly_rent=15000.0,
        monthly_labor_cost=35000.0,
        monthly_marketing_cost=3000.0,
        commission_rate=0.02,
        platform_fee_rate=0.06,
        initial_investment=600000.0,
    )
