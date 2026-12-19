"""Domain model for a store project."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Fields accepted by the Project constructor (order matches the interface).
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

# Adjustable operating parameters that are not constructor arguments.
PARAMETER_FIELDS = (
    "subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)

NUMERIC_FIELDS = tuple(f for f in PROJECT_FIELDS if f not in ("name", "city", "area", "business_circle_type", "categories"))


class Project:
    """A store business project containing location, category and cost data."""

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
        self.project_id = uuid.uuid4().hex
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

        # Adjustable parameters with PRD defaults.
        self.subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.price_elasticity_coefficient = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor = DEFAULT_CATEGORY_INFLUENCE_FACTOR

        self.file_path = None
        now = datetime.now()
        self.created_at = now
        self.last_modified_at = now

    def touch(self) -> None:
        """Record a modification timestamp."""
        self.last_modified_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project into a JSON-compatible dictionary."""
        data: Dict[str, Any] = {field: getattr(self, field) for field in PROJECT_FIELDS}
        data["categories"] = dict(self.categories)
        for field in PARAMETER_FIELDS:
            data[field] = getattr(self, field)
        data["project_id"] = self.project_id
        data["created_at"] = self.created_at.isoformat()
        data["last_modified_at"] = self.last_modified_at.isoformat()
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        kwargs = {field: data[field] for field in PROJECT_FIELDS}
        project = cls(**kwargs)
        for field in PARAMETER_FIELDS:
            if field in data:
                setattr(project, field, float(data[field]))
        if "project_id" in data:
            project.project_id = str(data["project_id"])
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(data["created_at"])
        if data.get("last_modified_at"):
            project.last_modified_at = datetime.fromisoformat(data["last_modified_at"])
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
