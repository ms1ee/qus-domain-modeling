"""Tiered cost rules (e.g. bulk ingredient discounts, delivery subsidies)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List


@dataclass
class TieredCostRule:
    """A discount that applies once a driver value reaches a threshold."""

    thresholdValue: float
    discountRate: float
    description: str

    def to_dict(self) -> dict:
        return {
            "thresholdValue": float(self.thresholdValue),
            "discountRate": float(self.discountRate),
            "description": str(self.description),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TieredCostRule":
        return cls(
            thresholdValue=float(data["thresholdValue"]),
            discountRate=float(data["discountRate"]),
            description=str(data.get("description", "")),
        )


def default_ingredient_tiers() -> List[TieredCostRule]:
    """Bulk purchasing tiers, keyed on monthly revenue."""
    return [
        TieredCostRule(80000.0, 0.03, "Bulk purchasing: monthly revenue >= 80,000 gives 3% ingredient discount"),
        TieredCostRule(150000.0, 0.06, "Bulk purchasing: monthly revenue >= 150,000 gives 6% ingredient discount"),
    ]


def default_platform_fee_tiers() -> List[TieredCostRule]:
    """Delivery subsidy tiers, keyed on monthly order count."""
    return [
        TieredCostRule(3000.0, 0.02, "Delivery subsidy: monthly orders >= 3,000 reduces platform fee by 2%"),
        TieredCostRule(6000.0, 0.04, "Delivery subsidy: monthly orders >= 6,000 reduces platform fee by 4%"),
    ]


def applicable_discount(value: float, rules: Iterable[TieredCostRule]) -> float:
    """Return the highest discount whose threshold is reached by ``value``."""
    best = 0.0
    for rule in rules:
        if value >= rule.thresholdValue and rule.discountRate > best:
            best = rule.discountRate
    return best
