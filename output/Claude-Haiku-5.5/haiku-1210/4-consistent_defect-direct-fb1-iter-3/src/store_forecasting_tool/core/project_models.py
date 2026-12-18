"""Project data model and shared constants for the store forecasting tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Paths (this file lives in src/store_forecasting_tool/core/)
# ---------------------------------------------------------------------------
PACKAGE_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = PACKAGE_DIR.parent
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

# ---------------------------------------------------------------------------
# Default model parameters
# ---------------------------------------------------------------------------
DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
PAYBACK_NOT_REACHED = 999.0      # sentinel: store does not pay back within model horizon
BREAK_EVEN_UNREACHED = 9999.0    # sentinel: contribution per order is not positive

# Parameters in the order they are entered by the user (used for reporting order).
PARAMETER_ORDER = (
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

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
NUMERIC_FIELDS = tuple(
    field for field in PARAMETER_ORDER if field not in TEXT_FIELDS and field != "categories"
)
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
NON_NEGATIVE_FIELDS = (
    "daily_customers",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)


def _check_hard_ranges(values: dict[str, Any]) -> None:
    """Raise ValueError for parameters outside their physically meaningful range."""
    if not str(values.get("name", "")).strip():
        raise ValueError("Project name must not be empty")
    longitude = values["longitude"]
    latitude = values["latitude"]
    if not -180.0 <= longitude <= 180.0:
        raise ValueError(f"longitude {longitude} is outside [-180, 180]")
    if not -90.0 <= latitude <= 90.0:
        raise ValueError(f"latitude {latitude} is outside [-90, 90]")
    if values["avg_item_price"] <= 0:
        raise ValueError("avg_item_price must be greater than 0")
    for field in NON_NEGATIVE_FIELDS:
        if values[field] < 0:
            raise ValueError(f"{field} must not be negative")
    for field in RATIO_FIELDS:
        if not 0.0 <= values[field] <= 1.0:
            raise ValueError(f"{field} {values[field]} must be within [0, 1]")
    for category, ratio in dict(values.get("categories") or {}).items():
        if not 0.0 <= float(ratio) <= 1.0:
            raise ValueError(f"Category '{category}' ratio {ratio} must be within [0, 1]")


class Project:
    """A single store project with its business, location and cost parameters."""

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: dict,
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
        raw = {
            "name": name,
            "longitude": float(longitude),
            "latitude": float(latitude),
            "categories": dict(categories or {}),
            "avg_item_price": float(avg_item_price),
            "daily_customers": float(daily_customers),
            "conversion_rate": float(conversion_rate),
            "ingredient_cost_ratio": float(ingredient_cost_ratio),
            "packaging_cost_ratio": float(packaging_cost_ratio),
            "monthly_rent": float(monthly_rent),
            "monthly_labor_cost": float(monthly_labor_cost),
            "monthly_marketing_cost": float(monthly_marketing_cost),
            "commission_rate": float(commission_rate),
            "platform_fee_rate": float(platform_fee_rate),
            "initial_investment": float(initial_investment),
        }
        _check_hard_ranges(raw)

        self.name = str(name)
        self.city = str(city)
        self.area = str(area)
        self.business_circle_type = str(business_circle_type)
        self.longitude = raw["longitude"]
        self.latitude = raw["latitude"]
        self.categories = {str(k): float(v) for k, v in raw["categories"].items()}
        self.avg_item_price = raw["avg_item_price"]
        self.daily_customers = raw["daily_customers"]
        self.conversion_rate = raw["conversion_rate"]
        self.ingredient_cost_ratio = raw["ingredient_cost_ratio"]
        self.packaging_cost_ratio = raw["packaging_cost_ratio"]
        self.monthly_rent = raw["monthly_rent"]
        self.monthly_labor_cost = raw["monthly_labor_cost"]
        self.monthly_marketing_cost = raw["monthly_marketing_cost"]
        self.commission_rate = raw["commission_rate"]
        self.platform_fee_rate = raw["platform_fee_rate"]
        self.initial_investment = raw["initial_investment"]

        # Adjustable operational variables (not constructor arguments).
        self.platform_subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor = DEFAULT_CATEGORY_INFLUENCE

    def to_dict(self) -> dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: dict[str, Any] = {}
        for field in PARAMETER_ORDER:
            value = getattr(self, field)
            data[field] = dict(value) if field == "categories" else value
        data["platform_subsidy_rate"] = self.platform_subsidy_rate
        data["price_elasticity"] = self.price_elasticity
        data["category_influence_factor"] = self.category_influence_factor
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by ``to_dict``."""
        kwargs: dict[str, Any] = {}
        for field in PARAMETER_ORDER:
            if field == "categories":
                kwargs[field] = dict(data.get(field) or {})
            elif field in TEXT_FIELDS:
                kwargs[field] = str(data.get(field, ""))
            else:
                kwargs[field] = float(data.get(field, 0.0) or 0.0)
        project = cls(**kwargs)
        project.platform_subsidy_rate = float(
            data.get("platform_subsidy_rate", DEFAULT_SUBSIDY_RATE)
        )
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE)
        )
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
