"""Domain models used by the store forecasting tool."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict

OPERATING_DAYS_PER_MONTH = 30


@dataclass(frozen=True)
class CostTier:
    """Volume-based cost tier.

    threshold_volume: monthly orders needed to reach the tier.
    discount_rate: ingredient discount obtained from bulk purchasing.
    subsidy_amount: monthly delivery subsidy income obtained when the tier is reached.
    """

    threshold_volume: int
    discount_rate: float
    subsidy_amount: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "threshold_volume": self.threshold_volume,
            "discount_rate": self.discount_rate,
            "subsidy_amount": self.subsidy_amount,
        }


REQUIRED_FIELDS = (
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

OPTIONAL_DEFAULTS: Dict[str, Any] = {
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
    "equipment_cost": 0.0,
    "depreciation_period_months": 36,
}


class Project:
    """A chain-restaurant store project used for forecasting and cost analysis.

    categories: dict mapping category name to its proportion of the menu.
    Optional attributes (set with defaults, adjustable later):
      subsidy_rate, price_elasticity, category_influence_factor,
      equipment_cost, depreciation_period_months.
    """

    def __init__(
        self,
        name,
        city,
        area,
        business_circle_type,
        longitude,
        latitude,
        categories,
        avg_item_price,
        daily_customers,
        conversion_rate,
        ingredient_cost_ratio,
        packaging_cost_ratio,
        monthly_rent,
        monthly_labor_cost,
        monthly_marketing_cost,
        commission_rate,
        platform_fee_rate,
        initial_investment,
    ):
        now = datetime.now()
        self.project_id = str(uuid.uuid4())
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories = {str(k).strip(): float(v) for k, v in dict(categories).items()}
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
        for attr, default in OPTIONAL_DEFAULTS.items():
            setattr(self, attr, default)
        self.file_path = ""
        self.created_at = now
        self.last_modified_at = now

    def touch(self) -> None:
        """Update the last-modified timestamp."""
        self.last_modified_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {field: getattr(self, field) for field in REQUIRED_FIELDS}
        data["project_id"] = self.project_id
        for attr in OPTIONAL_DEFAULTS:
            data[attr] = getattr(self, attr)
        data["created_at"] = self.created_at.isoformat(timespec="seconds")
        data["last_modified_at"] = self.last_modified_at.isoformat(timespec="seconds")
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by ``to_dict``."""
        project = cls(**{field: data[field] for field in REQUIRED_FIELDS})
        if data.get("project_id"):
            project.project_id = str(data["project_id"])
        for attr, default in OPTIONAL_DEFAULTS.items():
            value = data.get(attr, default)
            if isinstance(default, int):
                setattr(project, attr, int(value))
            else:
                setattr(project, attr, float(value))
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("last_modified_at"):
            project.last_modified_at = datetime.fromisoformat(str(data["last_modified_at"]))
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
