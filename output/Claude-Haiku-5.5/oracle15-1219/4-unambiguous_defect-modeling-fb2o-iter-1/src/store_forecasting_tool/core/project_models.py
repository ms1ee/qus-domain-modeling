"""Project data model: store inputs, cost parameters and tiered cost rules."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Mapping, Optional, Sequence, Union

from .validation import check_categories, check_name, validate_ranges

TIER_TARGETS = ("ingredient", "packaging", "commission", "platform_fee")


@dataclass
class TieredCostRule:
    """Tiered cost rule: a discount on one cost item once monthly revenue reaches a threshold."""

    threshold_value: float
    discount_rate: float
    description: str = ""
    target: str = "ingredient"

    def __post_init__(self) -> None:
        self.threshold_value = float(self.threshold_value)
        self.discount_rate = float(self.discount_rate)
        self.description = str(self.description or "")
        self.target = str(self.target).strip().lower()
        if self.threshold_value < 0:
            raise ValueError("tier threshold value must be >= 0")
        if not 0.0 <= self.discount_rate <= 1.0:
            raise ValueError("tier discount rate must be within 0 and 1")
        if self.target not in TIER_TARGETS:
            raise ValueError(f"tier target must be one of {', '.join(TIER_TARGETS)}")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "threshold_value": self.threshold_value,
            "discount_rate": self.discount_rate,
            "description": self.description,
            "target": self.target,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "TieredCostRule":
        return cls(
            threshold_value=data["threshold_value"],
            discount_rate=data["discount_rate"],
            description=data.get("description", ""),
            target=data.get("target", "ingredient"),
        )


def _parse_datetime(value: Any) -> Optional[datetime]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


class Project:
    """A store project holding all parameters required for the forecast and analysis."""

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
        operating_days: int = 30,
        subsidy_rate: float = 0.05,
        price_elasticity: float = 1.5,
        category_influence_factor: float = 1.0,
        tiered_cost_rules: Optional[Sequence[Union[TieredCostRule, Mapping[str, Any]]]] = None,
        project_id: Optional[str] = None,
        created_at: Any = None,
        last_saved_at: Any = None,
        file_path: Optional[str] = None,
    ) -> None:
        self.id = project_id or uuid.uuid4().hex
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        if not isinstance(categories, Mapping):
            raise ValueError("categories must be a mapping of category name to proportion")
        self.categories: Dict[str, float] = {
            str(key).strip(): float(value) for key, value in categories.items()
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
        self.operating_days = int(operating_days)
        self.subsidy_rate = float(subsidy_rate)
        self.price_elasticity = float(price_elasticity)
        self.category_influence_factor = float(category_influence_factor)
        self.tiered_cost_rules = [
            rule if isinstance(rule, TieredCostRule) else TieredCostRule.from_dict(rule)
            for rule in (tiered_cost_rules or [])
        ]
        self.created_at: datetime = _parse_datetime(created_at) or datetime.now()
        self.last_saved_at: Optional[datetime] = _parse_datetime(last_saved_at)
        self.file_path = file_path
        self.validate()

    # ------------------------------------------------------------------ #
    # Validation
    # ------------------------------------------------------------------ #
    def _numeric_values(self) -> Dict[str, Any]:
        return {
            "longitude": self.longitude,
            "latitude": self.latitude,
            "avg_item_price": self.avg_item_price,
            "daily_customers": self.daily_customers,
            "conversion_rate": self.conversion_rate,
            "ingredient_cost_ratio": self.ingredient_cost_ratio,
            "packaging_cost_ratio": self.packaging_cost_ratio,
            "monthly_rent": self.monthly_rent,
            "monthly_labor_cost": self.monthly_labor_cost,
            "monthly_marketing_cost": self.monthly_marketing_cost,
            "commission_rate": self.commission_rate,
            "platform_fee_rate": self.platform_fee_rate,
            "initial_investment": self.initial_investment,
            "operating_days": self.operating_days,
            "subsidy_rate": self.subsidy_rate,
            "price_elasticity": self.price_elasticity,
            "category_influence_factor": self.category_influence_factor,
        }

    def validate(self) -> None:
        """Raise ValueError listing every hard validation failure."""
        errors = []
        errors.extend(check_name(self.name))
        if not self.city:
            errors.append("city must not be empty")
        if not self.area:
            errors.append("area (region) must not be empty")
        errors.extend(validate_ranges(self._numeric_values()))
        errors.extend(check_categories(self.categories))
        if errors:
            raise ValueError("; ".join(errors))

    # ------------------------------------------------------------------ #
    # Serialisation
    # ------------------------------------------------------------------ #
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "city": self.city,
            "area": self.area,
            "business_circle_type": self.business_circle_type,
            "longitude": self.longitude,
            "latitude": self.latitude,
            "categories": dict(self.categories),
            "avg_item_price": self.avg_item_price,
            "daily_customers": self.daily_customers,
            "conversion_rate": self.conversion_rate,
            "ingredient_cost_ratio": self.ingredient_cost_ratio,
            "packaging_cost_ratio": self.packaging_cost_ratio,
            "monthly_rent": self.monthly_rent,
            "monthly_labor_cost": self.monthly_labor_cost,
            "monthly_marketing_cost": self.monthly_marketing_cost,
            "commission_rate": self.commission_rate,
            "platform_fee_rate": self.platform_fee_rate,
            "initial_investment": self.initial_investment,
            "operating_days": self.operating_days,
            "subsidy_rate": self.subsidy_rate,
            "price_elasticity": self.price_elasticity,
            "category_influence_factor": self.category_influence_factor,
            "tiered_cost_rules": [rule.to_dict() for rule in self.tiered_cost_rules],
            "created_at": self.created_at.isoformat(),
            "last_saved_at": self.last_saved_at.isoformat() if self.last_saved_at else None,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        return cls(
            name=data["name"],
            city=data["city"],
            area=data["area"],
            business_circle_type=data["business_circle_type"],
            longitude=data["longitude"],
            latitude=data["latitude"],
            categories=data["categories"],
            avg_item_price=data["avg_item_price"],
            daily_customers=data["daily_customers"],
            conversion_rate=data["conversion_rate"],
            ingredient_cost_ratio=data["ingredient_cost_ratio"],
            packaging_cost_ratio=data["packaging_cost_ratio"],
            monthly_rent=data["monthly_rent"],
            monthly_labor_cost=data["monthly_labor_cost"],
            monthly_marketing_cost=data["monthly_marketing_cost"],
            commission_rate=data["commission_rate"],
            platform_fee_rate=data["platform_fee_rate"],
            initial_investment=data["initial_investment"],
            operating_days=data.get("operating_days", 30),
            subsidy_rate=data.get("subsidy_rate", 0.05),
            price_elasticity=data.get("price_elasticity", 1.5),
            category_influence_factor=data.get("category_influence_factor", 1.0),
            tiered_cost_rules=data.get("tiered_cost_rules", []),
            project_id=data.get("id"),
            created_at=data.get("created_at"),
            last_saved_at=data.get("last_saved_at"),
        )

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
