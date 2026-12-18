"""Core data model for a satellite store project."""

from __future__ import annotations

import re
from typing import Any, Dict, Mapping, Union

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
DEFAULT_OPERATING_DAYS = 30
DEFAULT_DEPRECIATION_YEARS = 5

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

# Parameters that can be adjusted after a project is created.
ADJUSTABLE_PARAMETERS = (
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence",
    "operating_days",
)


def parse_categories(text: str) -> Dict[str, float]:
    """Parse text such as ``"staple:0.5;drink:0.3;snack:0.2"`` into a dict."""
    result: Dict[str, float] = {}
    for chunk in re.split(r"[;,|]", text):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = re.split(r"[:=]", chunk, maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"Invalid category entry '{chunk}', expected 'name:ratio'")
        name = parts[0].strip()
        if not name:
            raise ValueError(f"Category name is empty in '{chunk}'")
        try:
            ratio = float(parts[1].strip())
        except ValueError as exc:
            raise ValueError(f"Category ratio is not numeric in '{chunk}'") from exc
        result[name] = result.get(name, 0.0) + ratio
    if not result:
        raise ValueError("No categories were provided")
    return result


class Project:
    """A satellite store project with location, category, cost and investment data."""

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: Union[Mapping[str, float], str],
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
        if isinstance(categories, str):
            self.categories = parse_categories(categories)
        else:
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

        # Adjustable operating parameters (not part of the constructor signature).
        self.platform_subsidy_rate = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence = DEFAULT_CATEGORY_INFLUENCE
        self.operating_days = float(DEFAULT_OPERATING_DAYS)
        self.depreciation_years = float(DEFAULT_DEPRECIATION_YEARS)

    @property
    def monthly_depreciation(self) -> float:
        """Straight-line equipment depreciation per month."""
        months = self.depreciation_years * 12
        return self.initial_investment / months if months > 0 else 0.0

    def set_parameter(self, key: str, value: Any) -> None:
        """Set one of the adjustable operating parameters."""
        if key not in ADJUSTABLE_PARAMETERS:
            raise KeyError(f"'{key}' is not an adjustable parameter")
        setattr(self, key, float(value))

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {field: getattr(self, field) for field in PROJECT_FIELDS}
        data["categories"] = dict(self.categories)
        for key in ADJUSTABLE_PARAMETERS:
            data[key] = getattr(self, key)
        data["depreciation_years"] = self.depreciation_years
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        missing = [field for field in PROJECT_FIELDS if field not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        project = cls(**{field: data[field] for field in PROJECT_FIELDS})
        for key in ADJUSTABLE_PARAMETERS:
            if key in data:
                project.set_parameter(key, data[key])
        if "depreciation_years" in data:
            project.depreciation_years = float(data["depreciation_years"])
        return project

    def __repr__(self) -> str:
        return (
            f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r}, "
            f"business_circle_type={self.business_circle_type!r})"
        )
