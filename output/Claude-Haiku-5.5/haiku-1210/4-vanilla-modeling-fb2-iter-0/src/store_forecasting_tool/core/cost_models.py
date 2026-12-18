"""Cost item and tiered cost structure definitions."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class CostItem:
    """A monthly cost line. ``cost_type`` is either 'fixed' or 'variable'."""

    name: str
    cost_type: str
    amount: float


@dataclass(frozen=True)
class CostTier:
    """A volume-based tier: once monthly order volume reaches ``threshold`` the discount applies."""

    threshold: float
    discount_rate: float


# Ingredient discounts for bulk purchasing (keyed by monthly order volume)
INGREDIENT_COST_TIERS = (
    CostTier(threshold=3000.0, discount_rate=0.02),
    CostTier(threshold=6000.0, discount_rate=0.04),
    CostTier(threshold=9000.0, discount_rate=0.06),
)

# Delivery subsidies: platform commission rebate once volume thresholds are achieved
DELIVERY_SUBSIDY_TIERS = (
    CostTier(threshold=5000.0, discount_rate=0.10),
    CostTier(threshold=8000.0, discount_rate=0.20),
)


def resolve_tier_discount(tiers: Iterable[CostTier], volume: float) -> float:
    """Return the discount rate of the highest tier whose threshold is reached by ``volume``."""
    discount = 0.0
    for tier in sorted(tiers, key=lambda t: t.threshold):
        if volume >= tier.threshold:
            discount = tier.discount_rate
    return discount
