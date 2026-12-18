"""Data model describing a satellite store project."""

from __future__ import annotations

from typing import Any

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

TEXT_FIELDS: tuple[str, ...] = ("name", "city", "area", "business_circle_type")

NUMERIC_FIELDS: tuple[str, ...] = tuple(
    f for f in PROJECT_FIELDS if f not in TEXT_FIELDS and f != "categories"
)


class Project:
    """A satellite store project with location, category, and cost parameters.

    ``categories`` maps a category name to its share of the menu (ratios, ideally summing to 1).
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

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dictionary of all project fields."""
        data: dict[str, Any] = {}
        for field in PROJECT_FIELDS:
            value = getattr(self, field)
            data[field] = dict(value) if field == "categories" else value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        missing = [f for f in PROJECT_FIELDS if f not in data]
        if missing:
            raise KeyError(f"project data is missing fields: {', '.join(missing)}")
        return cls(**{field: data[field] for field in PROJECT_FIELDS})

    def copy_with(self, **changes: Any) -> "Project":
        """Return a new project with the given fields replaced."""
        data = self.to_dict()
        for key in changes:
            if key not in PROJECT_FIELDS:
                raise KeyError(f"unknown project field: {key}")
        data.update(changes)
        return Project.from_dict(data)

    def __repr__(self) -> str:
        return (
            f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r}, "
            f"business_circle_type={self.business_circle_type!r})"
        )
