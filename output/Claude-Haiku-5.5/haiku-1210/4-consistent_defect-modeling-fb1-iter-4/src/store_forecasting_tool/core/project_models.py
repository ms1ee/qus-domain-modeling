"""Domain model for a store business-planning project."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, Mapping

from .settings import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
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


class Project:
    """A store planning project: location, category mix, and cost/price parameters.

    Optional adjustment variables (platform subsidy rate, price elasticity coefficient,
    category influence factor) carry defaults and can be changed after construction.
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
        self.project_id = uuid.uuid4().hex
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

        # Adjustment variables with defaults from the PRD
        self.subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor = DEFAULT_CATEGORY_INFLUENCE_FACTOR

        self.file_path = None
        self.created_at = datetime.now()
        self.last_modified_at = self.created_at

    def touch(self) -> None:
        """Update the last-modified timestamp."""
        self.last_modified_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {field: getattr(self, field) for field in CONSTRUCTOR_FIELDS}
        data["categories"] = dict(self.categories)
        data.update(
            {
                "project_id": self.project_id,
                "subsidy_rate": self.subsidy_rate,
                "price_elasticity": self.price_elasticity,
                "category_influence_factor": self.category_influence_factor,
                "created_at": self.created_at.isoformat(),
                "last_modified_at": self.last_modified_at.isoformat(),
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Create a project from a dictionary produced by to_dict()."""
        missing = [field for field in CONSTRUCTOR_FIELDS if field not in data]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        project = cls(**{field: data[field] for field in CONSTRUCTOR_FIELDS})
        project.project_id = str(data.get("project_id", project.project_id))
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("last_modified_at"):
            project.last_modified_at = datetime.fromisoformat(str(data["last_modified_at"]))
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
