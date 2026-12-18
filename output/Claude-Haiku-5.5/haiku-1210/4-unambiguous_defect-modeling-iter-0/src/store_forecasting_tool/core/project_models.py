"""Domain model for a satellite store project."""

from __future__ import annotations

import copy
import uuid
from datetime import datetime
from typing import Any, Dict, Mapping

# Constructor fields (order matches the public interface).
CORE_FIELDS = (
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

# Adjustable parameters that are not constructor arguments; they carry defaults.
EXTRA_DEFAULTS: Dict[str, float] = {
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}


def _parse_time(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if not value:
        return datetime.now()
    return datetime.fromisoformat(str(value))


class Project:
    """A chain store project holding all planning inputs.

    ``categories`` maps category name to its proportion (ratio) of the menu.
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
        self.project_id: str = str(uuid.uuid4())
        self.name: str = str(name)
        self.city: str = str(city)
        self.area: str = str(area)
        self.business_circle_type: str = str(business_circle_type)
        self.longitude: float = float(longitude)
        self.latitude: float = float(latitude)
        self.categories: Dict[str, float] = {
            str(k).strip(): float(v) for k, v in dict(categories).items()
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

        # Adjustable simulation parameters (defaults from the PRD).
        self.platform_subsidy_rate: float = EXTRA_DEFAULTS["platform_subsidy_rate"]
        self.price_elasticity: float = EXTRA_DEFAULTS["price_elasticity"]
        self.category_influence_factor: float = EXTRA_DEFAULTS["category_influence_factor"]
        # Optional per-category influence factors (default 1.0 for each category).
        self.category_influence_factors: Dict[str, float] = {}

        self.file_path: str = ""
        now = datetime.now()
        self.created_at: datetime = now
        self.last_modified_at: datetime = now

    def touch(self) -> None:
        self.last_modified_at = datetime.now()

    def copy_with(self, **changes) -> "Project":
        """Return a shallow copy with selected attributes replaced."""
        new_project = copy.copy(self)
        for key, value in changes.items():
            setattr(new_project, key, value)
        return new_project

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {field: getattr(self, field) for field in CORE_FIELDS}
        data["categories"] = dict(self.categories)
        for field in EXTRA_DEFAULTS:
            data[field] = float(getattr(self, field))
        data["category_influence_factors"] = dict(self.category_influence_factors)
        data["project_id"] = self.project_id
        data["created_at"] = self.created_at.isoformat(timespec="seconds")
        data["last_modified_at"] = self.last_modified_at.isoformat(timespec="seconds")
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        missing = [field for field in CORE_FIELDS if field not in data]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        project = cls(**{field: data[field] for field in CORE_FIELDS})
        for field in EXTRA_DEFAULTS:
            if field in data and data[field] is not None:
                setattr(project, field, float(data[field]))
        factors = data.get("category_influence_factors") or {}
        project.category_influence_factors = {
            str(k): float(v) for k, v in dict(factors).items()
        }
        if data.get("project_id"):
            project.project_id = str(data["project_id"])
        project.created_at = _parse_time(data.get("created_at"))
        project.last_modified_at = _parse_time(data.get("last_modified_at"))
        return project

    def __repr__(self) -> str:
        return (
            f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r}, "
            f"business_circle_type={self.business_circle_type!r})"
        )
