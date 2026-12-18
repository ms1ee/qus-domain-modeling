"""Domain model for a store planning project."""

from __future__ import annotations

import copy
import uuid
from collections.abc import Mapping
from datetime import datetime

from .config import (
    DEFAULT_CATEGORY_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
)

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
CONSTRUCTOR_FIELDS = TEXT_FIELDS + NUMERIC_FIELDS + ("categories",)


def _normalize_categories(categories: Mapping) -> dict:
    if not isinstance(categories, Mapping) or not categories:
        raise ValueError("categories must be a non-empty mapping of category name to ratio")
    result = {}
    for name, ratio in categories.items():
        key = str(name).strip()
        if not key:
            raise ValueError("category names must not be empty")
        result[key] = float(ratio)
    return result


class Project:
    """A store planning project holding all business inputs."""

    def __init__(
        self,
        *,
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
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories = _normalize_categories(categories)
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

        # Adjustable forecasting parameters (not constructor arguments)
        self.subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_factor = DEFAULT_CATEGORY_FACTOR

        # Project bookkeeping
        self.project_id = str(uuid.uuid4())
        self.created_at = datetime.now().isoformat(timespec="seconds")
        self.last_saved_at = None
        self.file_path = None

    def to_dict(self) -> dict:
        data = {
            "project_id": self.project_id,
            "created_at": self.created_at,
            "last_saved_at": self.last_saved_at,
        }
        for field in CONSTRUCTOR_FIELDS:
            value = getattr(self, field)
            data[field] = dict(value) if field == "categories" else value
        data["subsidy_rate"] = self.subsidy_rate
        data["price_elasticity"] = self.price_elasticity
        data["category_factor"] = self.category_factor
        return data

    @classmethod
    def from_dict(cls, data: Mapping) -> "Project":
        missing = [f for f in CONSTRUCTOR_FIELDS if f not in data]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        project = cls(**{f: data[f] for f in CONSTRUCTOR_FIELDS})
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_factor = float(data.get("category_factor", DEFAULT_CATEGORY_FACTOR))
        if data.get("project_id"):
            project.project_id = str(data["project_id"])
        if data.get("created_at"):
            project.created_at = str(data["created_at"])
        project.last_saved_at = data.get("last_saved_at")
        return project

    def copy(self) -> "Project":
        return copy.deepcopy(self)

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
