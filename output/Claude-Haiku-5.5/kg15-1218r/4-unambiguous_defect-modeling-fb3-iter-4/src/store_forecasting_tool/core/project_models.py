"""Project data model for a chain restaurant store plan."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
DEFAULT_HOLIDAY_MULTIPLIER = 1.3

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

SETTING_DEFAULTS: Dict[str, float] = {
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    "holiday_multiplier": DEFAULT_HOLIDAY_MULTIPLIER,
}


class Project:
    """A store business plan: location, categories, cost parameters and forecast settings."""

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
        self.id: str = uuid.uuid4().hex
        self.name: str = str(name).strip()
        self.city: str = str(city).strip()
        self.area: str = str(area).strip()
        self.business_circle_type: str = str(business_circle_type).strip()
        self.longitude: float = float(longitude)
        self.latitude: float = float(latitude)
        self.categories: Dict[str, float] = {str(k).strip(): float(v) for k, v in dict(categories).items()}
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

        # Forecast configuration with PRD defaults; adjustable by the user.
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
        self.holiday_multiplier: float = DEFAULT_HOLIDAY_MULTIPLIER

        self.created_at: datetime = datetime.now()
        self.last_saved_at: Optional[datetime] = None
        self.file_path: Optional[str] = None

    def validate(self) -> List[str]:
        """Run range checks and consistency prompts; returns messages."""
        from ..core.validation import validate_project

        return validate_project(self)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {"id": self.id}
        for field in CONSTRUCTOR_FIELDS:
            value = getattr(self, field)
            data[field] = dict(value) if field == "categories" else value
        for field in SETTING_DEFAULTS:
            data[field] = getattr(self, field)
        data["created_at"] = self.created_at.isoformat()
        data["last_saved_at"] = self.last_saved_at.isoformat() if self.last_saved_at else None
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by to_dict()."""
        kwargs = {field: data[field] for field in CONSTRUCTOR_FIELDS}
        project = cls(**kwargs)
        if data.get("id"):
            project.id = str(data["id"])
        for field, default in SETTING_DEFAULTS.items():
            setattr(project, field, float(data.get(field, default)))
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(data["created_at"])
        if data.get("last_saved_at"):
            project.last_saved_at = datetime.fromisoformat(data["last_saved_at"])
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
