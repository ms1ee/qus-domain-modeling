"""Default business assumptions, industry benchmarks and tiered cost rules.

The mutable ``ASSUMPTIONS`` object is adjusted by the CLI scenario menu and
read by the prediction engine.
"""

from __future__ import annotations

from dataclasses import dataclass

DAYS_PER_MONTH = 30
EQUIPMENT_DEPRECIATION_MONTHS = 60
TARGET_PAYBACK_MONTHS = 36.0
BASE_ORDER_CONVERSION = 0.60
HOLIDAY_DATES = ("2024-01-01", "2024-02-10", "2024-02-11", "2024-02-12")

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_FACTOR = 1.0
DEFAULT_LOCATION_FACTOR = 1.0

LOCATION_FACTORS: dict[str, float] = {
    "commercial": 1.20,
    "office": 1.15,
    "university": 1.10,
    "transport hub": 1.30,
    "tourist": 1.25,
    "mixed": 1.05,
    "residential": 0.95,
}

# Industry-standard benchmark ranges (low, high)
BENCHMARKS: dict[str, tuple[float, float]] = {
    "conversion_rate": (0.10, 0.25),
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.02, 0.05),
    "commission_rate": (0.10, 0.22),
    "platform_fee_rate": (0.00, 0.06),
    "gross_profit_margin": (0.55, 0.75),
    "labor_revenue_ratio": (0.20, 0.30),
    "rent_revenue_ratio": (0.05, 0.12),
    "marketing_revenue_ratio": (0.02, 0.06),
}

# Tiered cost structures: (threshold, multiplier), checked from highest threshold down.
INGREDIENT_BULK_TIERS: tuple[tuple[float, float], ...] = (
    (400.0, 0.90),  # >= 400 orders/day: 10% ingredient discount
    (200.0, 0.95),  # >= 200 orders/day: 5% ingredient discount
)
DELIVERY_SUBSIDY_TIERS: tuple[tuple[float, float], ...] = (
    (6000.0, 0.80),  # >= 6000 orders/month: platform fee reduced by 20%
    (3000.0, 0.90),  # >= 3000 orders/month: platform fee reduced by 10%
)


@dataclass
class ScenarioAssumptions:
    """Adjustable scenario parameters."""

    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_factor: float = DEFAULT_CATEGORY_FACTOR

    def reset(self) -> None:
        self.subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_factor = DEFAULT_CATEGORY_FACTOR


ASSUMPTIONS = ScenarioAssumptions()
