"""Domain models for store projects."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..config import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
)


@dataclass
class TieredCostRule:
    """A tiered cost rule: when daily orders reach ``threshold`` the cost item gets a discount.

    ``cost_item`` is ``"ingredient"`` (bulk purchasing discount) or
    ``"delivery"`` (delivery/platform fee subsidy).
    """

    threshold: float
    discount_rate: float
    description: str = ""
    cost_item: str = "ingredient"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TieredCostRule":
        return cls(
            threshold=float(data["threshold"]),
            discount_rate=float(data["discount_rate"]),
            description=str(data.get("description", "")),
            cost_item=str(data.get("cost_item", "ingredient")).strip().lower() or "ingredient",
        )


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse text such as ``"rice:0.4,noodles:0.3,drinks:30%"`` into a dict.

    Values above 1 (or containing a percent sign) are treated as percentages.
    Raises ValueError on malformed input.
    """
    result: Dict[str, float] = {}
    if text is None:
        return result
    text = str(text).strip()
    if not text:
        return result
    for part in re.split(r"[;,\uff0c]", text):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, raw_value = part.rsplit(":", 1)
        elif "=" in part:
            name, raw_value = part.rsplit("=", 1)
        else:
            raise ValueError(f"Invalid category entry '{part}', expected name:proportion")
        name = name.strip()
        if not name:
            raise ValueError(f"Missing category name in '{part}'")
        is_percent = raw_value.strip().endswith("%")
        try:
            value = float(raw_value.strip().rstrip("%"))
        except ValueError as exc:
            raise ValueError(f"Invalid proportion for category '{name}'") from exc
        if is_percent or value > 1:
            value = value / 100.0
        result[name] = value
    return result


def _parse_datetime(value: Any, default: datetime) -> datetime:
    if not value:
        return default
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return default


class Project:
    """A store project holding all business inputs used by the forecasting model."""

    CORE_FIELDS = (
        "name",
        "city",
        "area",
        "business_circle_type",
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

    def __init__(
        self,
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
        self.name = str(name)
        self.city = str(city)
        self.area = str(area)
        self.business_circle_type = str(business_circle_type)
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: Dict[str, float] = {str(k): float(v) for k, v in dict(categories).items()}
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

        # Adjustable forecast variables (defaults from the PRD)
        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
        self.tiered_cost_rules: List[TieredCostRule] = []

        now = datetime.now()
        self.created_at: datetime = now
        self.last_modified_at: datetime = now
        self.file_path: Optional[str] = None
        self.source_file: Optional[str] = None

    def touch(self) -> None:
        """Update the last modified timestamp."""
        self.last_modified_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {field: getattr(self, field) for field in self.CORE_FIELDS}
        data["categories"] = dict(self.categories)
        data["platform_subsidy_rate"] = self.platform_subsidy_rate
        data["price_elasticity"] = self.price_elasticity
        data["category_influence_factor"] = self.category_influence_factor
        data["tiered_cost_rules"] = [rule.to_dict() for rule in self.tiered_cost_rules]
        data["created_at"] = self.created_at.isoformat()
        data["last_modified_at"] = self.last_modified_at.isoformat()
        data["source_file"] = self.source_file
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        missing = [f for f in cls.CORE_FIELDS if f not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs = {field: data[field] for field in cls.CORE_FIELDS}
        project = cls(categories=dict(data.get("categories", {})), **kwargs)
        project.platform_subsidy_rate = float(
            data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
        )
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        project.tiered_cost_rules = [
            TieredCostRule.from_dict(rule) for rule in data.get("tiered_cost_rules", [])
        ]
        now = datetime.now()
        project.created_at = _parse_datetime(data.get("created_at"), now)
        project.last_modified_at = _parse_datetime(data.get("last_modified_at"), now)
        project.source_file = data.get("source_file")
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
