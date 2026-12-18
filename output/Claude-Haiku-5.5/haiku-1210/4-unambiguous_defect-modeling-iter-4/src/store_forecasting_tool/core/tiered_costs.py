"""Tiered cost rules: bulk ingredient discounts and delivery subsidy thresholds."""

from dataclasses import dataclass
from typing import List, Sequence


@dataclass(frozen=True)
class TieredCostRule:
    threshold: float      # daily order threshold
    discount_rate: float  # discount applied when volume >= threshold
    description: str


INGREDIENT_BULK_TIERS: List[TieredCostRule] = [
    TieredCostRule(300.0, 0.03, "bulk ingredient purchasing discount (>= 300 orders/day)"),
    TieredCostRule(600.0, 0.06, "volume ingredient contract discount (>= 600 orders/day)"),
]

DELIVERY_SUBSIDY_TIERS: List[TieredCostRule] = [
    TieredCostRule(150.0, 0.10, "platform delivery fee subsidy (>= 150 orders/day)"),
    TieredCostRule(400.0, 0.20, "platform preferred-merchant subsidy (>= 400 orders/day)"),
]


def applicable_discount(tiers: Sequence[TieredCostRule], volume: float) -> float:
    """Highest discount rate whose threshold is reached by the given volume."""
    best = 0.0
    for tier in tiers:
        if volume >= tier.threshold:
            best = max(best, tier.discount_rate)
    return best


def effective_ingredient_ratio(ratio: float, daily_orders: float) -> float:
    return ratio * (1.0 - applicable_discount(INGREDIENT_BULK_TIERS, daily_orders))


def effective_platform_fee_rate(rate: float, daily_orders: float) -> float:
    return rate * (1.0 - applicable_discount(DELIVERY_SUBSIDY_TIERS, daily_orders))


def describe_tiers(tiers: Sequence[TieredCostRule]) -> List[str]:
    return [f"Daily orders >= {t.threshold:g}: {t.discount_rate:.0%} off ({t.description})"
            for t in tiers]
