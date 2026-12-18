"""Domain models used across the store forecasting tool."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional


DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0


@dataclass
class TieredCostRule:
    """A tiered cost rule: once the value reaches the threshold the discount applies."""

    threshold: float
    discount_rate: float
    description: str


@dataclass
class ValidationRule:
    """Allowed numeric range for a project field."""

    field_name: str
    min_value: float
    max_value: float
    message: str


@dataclass
class BenchmarkValue:
    """Industry benchmark value for a critical metric."""

    metric_name: str
    value: float
    source: str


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
INIT_FIELDS = TEXT_FIELDS + NUMERIC_FIELDS + ("categories",)


class Project:
    """A store feasibility project.

    Keyword arguments mirror the store data; additional operating parameters
    (platform subsidy rate, price elasticity coefficient, category influence
    factor) carry default values and can be adjusted afterwards.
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
        self.id: str = uuid.uuid4().hex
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

        # Operating parameters with defaults
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence: float = DEFAULT_CATEGORY_INFLUENCE

        # Bookkeeping
        self.file_path: Optional[str] = None
        self.created_at: datetime = datetime.now()
        self.last_modified_at: datetime = self.created_at

    def touch(self) -> None:
        """Mark the project as modified now."""
        self.last_modified_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "city": self.city,
            "area": self.area,
            "business_circle_type": self.business_circle_type,
            "longitude": self.longitude,
            "latitude": self.latitude,
            "categories": dict(self.categories),
        }
        for field in NUMERIC_FIELDS:
            if field in ("longitude", "latitude"):
                continue
            data[field] = getattr(self, field)
        data.update(
            {
                "platform_subsidy_rate": self.platform_subsidy_rate,
                "price_elasticity": self.price_elasticity,
                "category_influence": self.category_influence,
                "file_path": self.file_path,
                "created_at": self.created_at.isoformat(),
                "last_modified_at": self.last_modified_at.isoformat(),
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        missing = [field for field in INIT_FIELDS if field not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        project = cls(**{field: data[field] for field in INIT_FIELDS})
        project.id = str(data.get("id", project.id))
        project.platform_subsidy_rate = float(
            data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
        )
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence = float(
            data.get("category_influence", DEFAULT_CATEGORY_INFLUENCE)
        )
        project.file_path = data.get("file_path")
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("last_modified_at"):
            project.last_modified_at = datetime.fromisoformat(str(data["last_modified_at"]))
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
