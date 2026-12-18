"""Core data models of the store forecasting tool."""

from __future__ import annotations

import copy
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36

# Location factors (exposure multipliers) keyed by business district keyword.
# Matching is done by substring on the lower-cased business district type.
BUSINESS_CIRCLE_FACTORS: Dict[str, float] = {
    "tourist": 1.30,
    "commercial": 1.25,
    "transport": 1.20,
    "business": 1.20,
    "office": 1.15,
    "university": 1.15,
    "mixed": 1.10,
    "residential": 1.00,
}
DEFAULT_LOCATION_FACTOR = 1.0


@dataclass
class TieredCostRule:
    """A tiered cost rule that applies a discount once a volume threshold is reached.

    threshold: monthly order count that activates the rule.
    discount_rate: fractional discount applied to the target cost.
    target: "ingredient" (bulk purchasing) or "platform_fee" (delivery subsidy).
    """

    rule_id: str
    threshold: float
    discount_rate: float
    description: str
    target: str = "ingredient"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TieredCostRule":
        return cls(
            rule_id=str(data["rule_id"]),
            threshold=float(data["threshold"]),
            discount_rate=float(data["discount_rate"]),
            description=str(data.get("description", "")),
            target=str(data.get("target", "ingredient")),
        )


def default_tiered_rules() -> List[TieredCostRule]:
    return [
        TieredCostRule(
            "BULK_INGREDIENT",
            6000.0,
            0.05,
            "Ingredient bulk-purchase discount when monthly orders reach 6000",
            "ingredient",
        ),
        TieredCostRule(
            "DELIVERY_SUBSIDY",
            9000.0,
            0.20,
            "Platform fee reduction when monthly orders reach 9000",
            "platform_fee",
        ),
    ]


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


def _parse_datetime(value: Any, fallback: datetime) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return fallback
    return fallback


class Project:
    """A store planning project: geography, categories, cost and forecast parameters."""

    def __init__(
        self,
        name: str,
        city: str = "",
        area: str = "",
        business_circle_type: str = "",
        longitude: float = 0.0,
        latitude: float = 0.0,
        categories: Optional[Dict[str, float]] = None,
        avg_item_price: float = 0.0,
        daily_customers: float = 0.0,
        conversion_rate: float = 0.0,
        ingredient_cost_ratio: float = 0.0,
        packaging_cost_ratio: float = 0.0,
        monthly_rent: float = 0.0,
        monthly_labor_cost: float = 0.0,
        monthly_marketing_cost: float = 0.0,
        commission_rate: float = 0.0,
        platform_fee_rate: float = 0.0,
        initial_investment: float = 0.0,
    ) -> None:
        self.project_id: str = uuid.uuid4().hex
        self.name: str = str(name).strip()
        self.city: str = str(city).strip()
        self.area: str = str(area).strip()
        self.business_circle_type: str = str(business_circle_type).strip()
        self.longitude: float = float(longitude)
        self.latitude: float = float(latitude)
        self.categories: Dict[str, float] = {
            str(k): float(v) for k, v in (categories or {}).items()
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

        # Forecast model parameters (adjustable from the CLI).
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity_coefficient: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
        self.tiered_rules: List[TieredCostRule] = default_tiered_rules()

        self.file_path: Optional[str] = None
        self.created_at: datetime = datetime.now()
        self.last_modified_at: datetime = self.created_at

    def touch(self) -> None:
        """Mark the project as modified now."""
        self.last_modified_at = datetime.now()

    def copy(self) -> "Project":
        """Return an independent deep copy of this project."""
        return copy.deepcopy(self)

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {field: getattr(self, field) for field in CORE_FIELDS}
        data.update(
            {
                "project_id": self.project_id,
                "platform_subsidy_rate": self.platform_subsidy_rate,
                "price_elasticity_coefficient": self.price_elasticity_coefficient,
                "category_influence_factor": self.category_influence_factor,
                "tiered_rules": [rule.to_dict() for rule in self.tiered_rules],
                "created_at": self.created_at.isoformat(),
                "last_modified_at": self.last_modified_at.isoformat(),
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        kwargs = {field: data[field] for field in CORE_FIELDS if field in data}
        if "name" not in kwargs:
            raise ValueError("Project data is missing the 'name' field")
        project = cls(**kwargs)
        project.project_id = str(data.get("project_id", project.project_id))
        project.platform_subsidy_rate = float(
            data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
        )
        project.price_elasticity_coefficient = float(
            data.get("price_elasticity_coefficient", DEFAULT_PRICE_ELASTICITY)
        )
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        rules = data.get("tiered_rules")
        if rules:
            project.tiered_rules = [TieredCostRule.from_dict(r) for r in rules]
        project.created_at = _parse_datetime(data.get("created_at"), project.created_at)
        project.last_modified_at = _parse_datetime(
            data.get("last_modified_at"), project.created_at
        )
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
