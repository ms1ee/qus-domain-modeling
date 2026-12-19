"""Core project data model."""

from __future__ import annotations

import copy
import uuid
from datetime import datetime
from typing import Any, Dict, Mapping

from .validation import check_ranges

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5

# Order in which the parameters are entered by the user (fixed order).
INPUT_PARAMETER_ORDER = (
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

# Constructor fields of Project (also used for JSON serialisation).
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
    """A store project: geography, categories, costs and forecast parameters."""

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
        self.id = uuid.uuid4().hex[:12]
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: Dict[str, float] = {str(k).strip(): float(v) for k, v in dict(categories).items()}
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

        # Forecast adjustment parameters (not part of the constructor signature).
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence: Dict[str, float] = {k: 1.0 for k in self.categories}

        self.file_path = ""
        now = datetime.now()
        self.created_at = now
        self.updated_at = now

        if not self.name:
            raise ValueError("Store name must not be empty.")
        errors = check_ranges(self)
        if errors:
            raise ValueError("; ".join(errors))

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {"id": self.id}
        for field in PROJECT_FIELDS:
            data[field] = getattr(self, field)
        data["subsidy_rate"] = self.subsidy_rate
        data["price_elasticity"] = self.price_elasticity
        data["category_influence"] = dict(self.category_influence)
        data["created_at"] = self.created_at.isoformat()
        data["updated_at"] = self.updated_at.isoformat()
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        kwargs = {field: data[field] for field in PROJECT_FIELDS}
        project = cls(**kwargs)
        if data.get("id"):
            project.id = str(data["id"])
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        influence = data.get("category_influence") or {}
        project.category_influence = {
            k: float(influence.get(k, 1.0)) for k in project.categories
        }
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(data["created_at"])
        if data.get("updated_at"):
            project.updated_at = datetime.fromisoformat(data["updated_at"])
        return project

    def copy_with(self, **changes) -> "Project":
        """Return a shallow copy of the project with some attributes replaced."""
        clone = copy.copy(self)
        clone.categories = dict(self.categories)
        clone.category_influence = dict(self.category_influence)
        for key, value in changes.items():
            setattr(clone, key, value)
        return clone

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
