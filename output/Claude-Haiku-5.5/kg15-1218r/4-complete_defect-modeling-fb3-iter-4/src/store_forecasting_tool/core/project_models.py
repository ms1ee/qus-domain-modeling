"""Domain models for store business planning projects."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
DEFAULT_DEPRECIATION_YEARS = 3.0


@dataclass(frozen=True)
class TieredCostRule:
    """A volume-based discount rule applied to a cost item.

    threshold_value: minimum average daily orders needed to activate the rule.
    discount_rate: fraction of the cost item that is discounted (0-1).
    applies_to: cost item the rule applies to (e.g. "ingredient_cost").
    """

    threshold_value: float
    discount_rate: float
    applies_to: str


class Project:
    """A store business planning project.

    The constructor signature is the public contract used across the package.
    Forecast-related parameters (platform subsidy rate, price elasticity,
    category influence factor) and depreciation settings are optional attributes
    with defaults that can be adjusted after construction.
    """

    INIT_FIELDS = (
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

    OPTIONAL_FIELDS = (
        "platform_subsidy_rate",
        "price_elasticity_coefficient",
        "category_influence_factor",
        "depreciation_years",
    )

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

        # Optional forecast / finance parameters with defaults.
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity_coefficient: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
        self.depreciation_years: float = DEFAULT_DEPRECIATION_YEARS

        # Bookkeeping.
        self.file_path: str | None = None
        now = datetime.now()
        self.created_at: datetime = now
        self.last_modified_at: datetime = now

    def touch(self) -> None:
        """Update the last modification timestamp."""
        self.last_modified_at = datetime.now()

    def to_dict(self) -> dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: dict[str, Any] = {field: getattr(self, field) for field in self.INIT_FIELDS}
        data["categories"] = dict(self.categories)
        for field in self.OPTIONAL_FIELDS:
            data[field] = getattr(self, field)
        data["created_at"] = self.created_at.isoformat()
        data["last_modified_at"] = self.last_modified_at.isoformat()
        data["file_path"] = self.file_path
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        missing = [field for field in cls.INIT_FIELDS if field not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        project = cls(**{field: data[field] for field in cls.INIT_FIELDS})
        for field in cls.OPTIONAL_FIELDS:
            if data.get(field) is not None:
                setattr(project, field, float(data[field]))
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("last_modified_at"):
            project.last_modified_at = datetime.fromisoformat(str(data["last_modified_at"]))
        project.file_path = data.get("file_path")
        return project

    def __repr__(self) -> str:
        return (
            f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r}, "
            f"avg_item_price={self.avg_item_price})"
        )
