"""Tiered cost structure rules (bulk purchasing and delivery subsidies)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass
class TieredCostRule:
    """Discount applied to a cost when monthly revenue reaches ``threshold``."""

    threshold: float
    discount_rate: float
    description: str


INGREDIENT_BULK_RULES = [
    TieredCostRule(60000.0, 0.03, "Bulk ingredient purchasing: 3% off ingredient cost"),
    TieredCostRule(120000.0, 0.06, "Bulk ingredient purchasing: 6% off ingredient cost"),
]

DELIVERY_SUBSIDY_RULES = [
    TieredCostRule(90000.0, 0.10, "Delivery subsidy: 10% off platform fee"),
]


def applicable_discount(rules: Iterable[TieredCostRule], revenue: float) -> float:
    """Return the highest discount rate whose threshold is reached by ``revenue``."""
    best = 0.0
    for rule in rules:
        if revenue >= rule.threshold:
            best = max(best, rule.discount_rate)
    return best
