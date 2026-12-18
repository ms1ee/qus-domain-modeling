"""Project data model for satellite store planning."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

PROJECT_FIELDS = (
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


class Project:
    """A satellite store planning project.

    All business parameters are required keyword arguments. Rates are stored
    as fractions (0.35 means 35%). ``categories`` maps category name to its
    proportion of sales.

    Simulation parameters (platform subsidy rate, price elasticity and
    per-category influence factors) carry default values and can be adjusted
    after construction.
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
        self.categories: Dict[str, float] = {
            str(key): float(value) for key, value in dict(categories or {}).items()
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

        # Simulation parameters (adjustable, not part of the constructor)
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence: Dict[str, float] = {
            category: DEFAULT_CATEGORY_INFLUENCE for category in self.categories
        }

        # Metadata
        now = datetime.now().isoformat(timespec="seconds")
        self.created_at: str = now
        self.updated_at: str = now
        self.file_path: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {field: getattr(self, field) for field in PROJECT_FIELDS}
        data["categories"] = dict(self.categories)
        data["subsidy_rate"] = self.subsidy_rate
        data["price_elasticity"] = self.price_elasticity
        data["category_influence"] = dict(self.category_influence)
        data["created_at"] = self.created_at
        data["updated_at"] = self.updated_at
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        kwargs = {field: data[field] for field in PROJECT_FIELDS}
        project = cls(**kwargs)
        if "subsidy_rate" in data:
            project.subsidy_rate = float(data["subsidy_rate"])
        if "price_elasticity" in data:
            project.price_elasticity = float(data["price_elasticity"])
        if "category_influence" in data:
            project.category_influence = {
                str(k): float(v) for k, v in dict(data["category_influence"]).items()
            }
        for name in project.categories:
            project.category_influence.setdefault(name, DEFAULT_CATEGORY_INFLUENCE)
        if data.get("created_at"):
            project.created_at = str(data["created_at"])
        if data.get("updated_at"):
            project.updated_at = str(data["updated_at"])
        return project
