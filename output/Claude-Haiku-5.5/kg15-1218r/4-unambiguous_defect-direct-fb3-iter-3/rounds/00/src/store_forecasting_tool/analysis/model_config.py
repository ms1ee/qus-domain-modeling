"""Adjustable model parameters for the forecasting and cost engines."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

# Exposure factors by business district type (location-based traffic multiplier).
BUSINESS_CIRCLE_EXPOSURE_FACTORS: Dict[str, float] = {
    "commercial_core": 1.30,
    "business_district": 1.20,
    "transport_hub": 1.25,
    "university": 1.10,
    "tourist": 1.15,
    "residential": 1.00,
    "industrial": 0.85,
    "suburban": 0.80,
}


@dataclass
class ModelSettings:
    """Scenario settings that users may adjust from the CLI."""

    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE
    holiday_multiplier: float = 1.30
    base_instore_rate: float = 0.35
    days_per_month: int = 30
    depreciation_months: int = 36
    exposure_factors: Dict[str, float] = field(
        default_factory=lambda: dict(BUSINESS_CIRCLE_EXPOSURE_FACTORS)
    )
