"""Core data model for a satellite store project."""

from __future__ import annotations

import copy as _copy
from typing import Any

# Scenario parameters that can be adjusted by the user (with defaults from the PRD).
DEFAULT_SCENARIO: dict[str, float] = {
    "platform_subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}

PROJECT_FIELDS: tuple[str, ...] = (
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


def parse_category_text(raw: str) -> dict[str, float]:
    """Parse ``"staple:0.5, drink:0.2"`` into ``{"staple": 0.5, "drink": 0.2}``."""
    categories: dict[str, float] = {}
    for part in str(raw).split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"invalid category entry '{part}', expected name:ratio")
        name, ratio = part.split(":", 1)
        name = name.strip()
        if not name:
            raise ValueError(f"empty category name in '{part}'")
        categories[name] = float(ratio)
    return categories


class Project:
    """A satellite store project: location, category mix and cost parameters.

    ``categories`` maps category name to its share of the menu (three-level
    category proportions). ``scenario`` holds the adjustable simulation
    parameters (platform subsidy, price elasticity, category influence factor).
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
    ) -> None:
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: dict[str, float] = {
            str(k).strip(): float(v) for k, v in dict(categories or {}).items()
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
        self.scenario: dict[str, float] = dict(DEFAULT_SCENARIO)

    def set_scenario(self, **values: float) -> None:
        """Update simulation parameters; unknown keys raise KeyError."""
        for key, value in values.items():
            if key not in DEFAULT_SCENARIO:
                raise KeyError(f"unknown scenario parameter '{key}'")
            self.scenario[key] = float(value)

    def copy(self) -> "Project":
        """Return an independent deep copy of this project."""
        return _copy.deepcopy(self)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {field: getattr(self, field) for field in PROJECT_FIELDS}
        data["scenario"] = dict(self.scenario)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        missing = [field for field in PROJECT_FIELDS if field not in data]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        kwargs = {field: data[field] for field in PROJECT_FIELDS}
        project = cls(**kwargs)
        for key, value in (data.get("scenario") or {}).items():
            if key in DEFAULT_SCENARIO:
                project.scenario[key] = float(value)
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
