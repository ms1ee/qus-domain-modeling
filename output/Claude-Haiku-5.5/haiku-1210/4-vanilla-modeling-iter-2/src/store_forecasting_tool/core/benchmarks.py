"""Industry benchmark values and ingredient cost tiers used by the analysis."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class BenchmarkValue:
    """An industry reference range for a critical metric."""

    metric_name: str
    low: float
    high: float
    source: str

    def is_within(self, value: float) -> bool:
        """Return True when ``value`` lies inside the benchmark range."""
        return self.low <= float(value) <= self.high


_CHAIN_SOURCE = "Chain quick-service restaurant industry typical range (internal benchmark)"

BENCHMARKS: Dict[str, BenchmarkValue] = {
    "conversion_rate": BenchmarkValue(
        "conversion_rate", 0.08, 0.20, _CHAIN_SOURCE),
    "ingredient_cost_ratio": BenchmarkValue(
        "ingredient_cost_ratio", 0.28, 0.36, _CHAIN_SOURCE),
    "packaging_cost_ratio": BenchmarkValue(
        "packaging_cost_ratio", 0.03, 0.07, _CHAIN_SOURCE),
    "commission_rate": BenchmarkValue(
        "commission_rate", 0.00, 0.20, _CHAIN_SOURCE),
    "platform_fee_rate": BenchmarkValue(
        "platform_fee_rate", 0.00, 0.10, _CHAIN_SOURCE),
    "labor_cost_ratio": BenchmarkValue(
        "labor_cost_ratio", 0.18, 0.30, _CHAIN_SOURCE),
    "rent_cost_ratio": BenchmarkValue(
        "rent_cost_ratio", 0.05, 0.12, _CHAIN_SOURCE),
}

GROSS_MARGIN_BENCHMARK_PERCENT = 65.0
PAYBACK_BENCHMARK_MONTHS = 36.0


@dataclass(frozen=True)
class CostTier:
    """A tiered cost rule: once monthly purchase value reaches threshold, discount applies."""

    threshold: float
    discount_rate: float
    description: str


INGREDIENT_COST_TIERS: Tuple[CostTier, ...] = (
    CostTier(0.0, 0.0, "Standard purchasing (monthly purchase value below 150k CNY)"),
    CostTier(150000.0, 0.03, "Bulk tier 1: 3% ingredient discount"),
    CostTier(300000.0, 0.06, "Bulk tier 2: 6% ingredient discount"),
)


def ingredient_tier_discount(monthly_purchase_value: float) -> float:
    """Return the ingredient discount rate applicable to a monthly purchase value."""
    rate = 0.0
    for tier in INGREDIENT_COST_TIERS:
        if float(monthly_purchase_value) >= tier.threshold:
            rate = tier.discount_rate
    return rate
