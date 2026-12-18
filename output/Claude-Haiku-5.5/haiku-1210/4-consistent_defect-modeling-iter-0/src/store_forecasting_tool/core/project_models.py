"""Core data model for a satellite store planning project."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_FACTOR = 1.0

# Numeric store fields (order used for persistence and CSV import)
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

# Fields expressed as a proportion (0-1); percentages such as 30 are converted on import
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

# Parameters in the fixed order in which they are entered by the user.
# Sensitivity factors are reported in this order.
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

# Operational variables that can be adjusted after project creation
ADJUSTABLE_PARAMETERS = ("subsidy_rate", "price_elasticity", "category_factor")

SENSITIVITY_PARAMETERS = INPUT_PARAMETER_ORDER + ADJUSTABLE_PARAMETERS


class Project:
    """A store planning project with all business inputs."""

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: Dict[str, float],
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

        # Adjustable operational variables (defaults from the PRD)
        self.subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_factor = DEFAULT_CATEGORY_FACTOR

        # Project metadata
        self.project_id = uuid.uuid4().hex
        self.file_path = ""
        now = datetime.now()
        self.created_at = now
        self.updated_at = now

    def touch(self) -> None:
        """Update the modification timestamp."""
        self.updated_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {
            "id": self.project_id,
            "name": self.name,
            "filePath": self.file_path,
            "createdAt": self.created_at.isoformat(),
            "updatedAt": self.updated_at.isoformat(),
            "city": self.city,
            "area": self.area,
            "business_circle_type": self.business_circle_type,
            "categories": dict(self.categories),
        }
        for field in NUMERIC_FIELDS:
            data[field] = getattr(self, field)
        for field in ADJUSTABLE_PARAMETERS:
            data[field] = getattr(self, field)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by to_dict."""
        numeric = {field: float(data.get(field, 0.0) or 0.0) for field in NUMERIC_FIELDS}
        project = cls(
            name=str(data.get("name", "")),
            city=str(data.get("city", "")),
            area=str(data.get("area", "")),
            business_circle_type=str(data.get("business_circle_type", "")),
            categories=dict(data.get("categories", {})),
            **numeric,
        )
        project.project_id = str(data.get("id", project.project_id))
        project.file_path = str(data.get("filePath", ""))
        if data.get("createdAt"):
            project.created_at = datetime.fromisoformat(str(data["createdAt"]))
        if data.get("updatedAt"):
            project.updated_at = datetime.fromisoformat(str(data["updatedAt"]))
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_factor = float(data.get("category_factor", DEFAULT_CATEGORY_FACTOR))
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
