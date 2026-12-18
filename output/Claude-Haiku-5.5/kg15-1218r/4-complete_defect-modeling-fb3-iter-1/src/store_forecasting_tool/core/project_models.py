"""Project data model for a satellite store."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Mapping

DAYS_PER_MONTH = 30

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY_COEFFICIENT = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Tiered cost rules: the highest satisfied threshold per target applies.
# target "ingredient": bulk purchasing discount on ingredient cost.
# target "platform_fee": delivery subsidy on platform service fee.
DEFAULT_TIERED_COST_RULES: tuple[dict[str, Any], ...] = (
    {
        "target": "ingredient",
        "threshold": 150000.0,
        "discount_rate": 0.03,
        "description": "Bulk ingredient purchasing: 3% off when monthly revenue reaches 150,000",
    },
    {
        "target": "ingredient",
        "threshold": 300000.0,
        "discount_rate": 0.06,
        "description": "Bulk ingredient purchasing: 6% off when monthly revenue reaches 300,000",
    },
    {
        "target": "platform_fee",
        "threshold": 200000.0,
        "discount_rate": 0.20,
        "description": "Delivery subsidy: 20% off platform fee when monthly revenue reaches 200,000",
    },
)

CONSTRUCTOR_FIELDS: tuple[str, ...] = (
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

NUMERIC_FIELDS: tuple[str, ...] = (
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


class Project:
    """A satellite store project with business, location, category and cost inputs.

    Constructor arguments follow the interface contract. Extended settings
    (subsidy, elasticity, category influence factor, tiered cost rules) and
    metadata are attributes initialised with defaults.
    """

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: Mapping[str, float],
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
            str(key).strip(): float(value) for key, value in dict(categories).items()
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

        # Extended settings (not part of the constructor signature).
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity_coefficient: float = DEFAULT_PRICE_ELASTICITY_COEFFICIENT
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
        self.tiered_cost_rules: list[dict[str, Any]] = [dict(rule) for rule in DEFAULT_TIERED_COST_RULES]

        # Metadata.
        self.project_id: str = uuid.uuid4().hex
        self.created_at: datetime = datetime.now()
        self.last_saved_at: datetime | None = None
        self.file_path: str | None = None

    def rough_monthly_revenue(self) -> float:
        """Quick revenue estimate used for consistency checks and CSV summaries."""
        return max(self.daily_customers, 0.0) * self.conversion_rate * self.avg_item_price * DAYS_PER_MONTH

    def to_dict(self) -> dict[str, Any]:
        """Serialise the project to a JSON-compatible dictionary."""
        data: dict[str, Any] = {field: getattr(self, field) for field in CONSTRUCTOR_FIELDS}
        data["categories"] = dict(self.categories)
        data.update(
            {
                "platform_subsidy_rate": self.platform_subsidy_rate,
                "price_elasticity_coefficient": self.price_elasticity_coefficient,
                "category_influence_factor": self.category_influence_factor,
                "tiered_cost_rules": [dict(rule) for rule in self.tiered_cost_rules],
                "project_id": self.project_id,
                "created_at": self.created_at.isoformat(),
                "last_saved_at": self.last_saved_at.isoformat() if self.last_saved_at else None,
                "file_path": self.file_path,
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Create a project from a dictionary produced by to_dict()."""
        missing = [field for field in CONSTRUCTOR_FIELDS if field not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        project = cls(**{field: data[field] for field in CONSTRUCTOR_FIELDS})
        project.platform_subsidy_rate = float(
            data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
        )
        project.price_elasticity_coefficient = float(
            data.get("price_elasticity_coefficient", DEFAULT_PRICE_ELASTICITY_COEFFICIENT)
        )
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        rules = data.get("tiered_cost_rules")
        if rules is not None:
            project.tiered_cost_rules = [dict(rule) for rule in rules]
        if data.get("project_id"):
            project.project_id = str(data["project_id"])
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("last_saved_at"):
            project.last_saved_at = datetime.fromisoformat(str(data["last_saved_at"]))
        project.file_path = data.get("file_path")
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
