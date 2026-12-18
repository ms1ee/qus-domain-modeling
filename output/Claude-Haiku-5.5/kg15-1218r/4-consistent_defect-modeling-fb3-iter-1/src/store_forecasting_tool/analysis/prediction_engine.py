"""Order volume forecasting engine.

Conversion chain:
    exposure (location factor x daily passing customers)
    -> in-store conversion (base rate x category match factor)
    -> order conversion (conversion rate x price-sensitivity uplift from subsidy)
"""
from __future__ import annotations

import math
from typing import Any, Dict

from ..core.project_models import Project
from .time_series import stl_decompose

BASE_IN_STORE_CONVERSION_RATE = 0.35
DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5

# Module-level settings (adjustable through set_subsidy_parameters).
PLATFORM_SUBSIDY_RATE = DEFAULT_PLATFORM_SUBSIDY_RATE
PRICE_ELASTICITY_COEFFICIENT = DEFAULT_PRICE_ELASTICITY

# Category influence factors (default 1.0 for every category).
CATEGORY_INFLUENCE_FACTORS: Dict[str, float] = {}

# Exposure (location) factors by business district type.
EXPOSURE_FACTORS: Dict[str, float] = {
    "transport hub": 1.30,
    "tourist": 1.25,
    "commercial": 1.20,
    "office": 1.15,
    "university": 1.10,
    "community": 0.95,
    "residential": 0.90,
}

# Weekly seasonality pattern (Mon..Sun) and period multipliers.
WEEKLY_PATTERN = (0.92, 0.94, 0.96, 0.98, 1.10, 1.22, 1.18)
PERIOD_MULTIPLIERS = {"weekday": 1.00, "weekend": 1.20, "holiday": 1.45}
CURVE_LENGTH = 28


def set_subsidy_parameters(subsidy_rate: float, price_elasticity: float) -> None:
    """Set the platform subsidy rate and price elasticity coefficient."""
    global PLATFORM_SUBSIDY_RATE, PRICE_ELASTICITY_COEFFICIENT
    PLATFORM_SUBSIDY_RATE = float(subsidy_rate)
    PRICE_ELASTICITY_COEFFICIENT = float(price_elasticity)


def location_exposure_factor(business_circle_type: str) -> float:
    """Return the exposure factor for a business district type."""
    key = (business_circle_type or "").strip().lower()
    for name, factor in EXPOSURE_FACTORS.items():
        if name in key:
            return factor
    return 1.0


def category_influence_factor(categories: Dict[str, float]) -> float:
    """Return the proportion-weighted category influence factor (1.0 by default)."""
    if not categories:
        return 1.0
    total = sum(categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(ratio * CATEGORY_INFLUENCE_FACTORS.get(name, 1.0)
                   for name, ratio in categories.items())
    return weighted / total


def build_order_volume_curves(base_orders: float) -> Dict[str, Dict[str, list]]:
    """Generate STL-decomposed order volume curves for weekday, weekend and holiday."""
    curves: Dict[str, Dict[str, list]] = {}
    for period_type, multiplier in PERIOD_MULTIPLIERS.items():
        series = [
            base_orders * multiplier * WEEKLY_PATTERN[day % 7]
            * (1.0 + 0.03 * math.sin(2.0 * math.pi * day / CURVE_LENGTH))
            for day in range(CURVE_LENGTH)
        ]
        curves[period_type] = stl_decompose(series, period=7)
    return curves


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Predict average daily orders and related forecasting quantities."""
    location_factor = location_exposure_factor(project.business_circle_type)
    exposure = max(float(project.daily_customers), 0.0) * location_factor

    category_factor = category_influence_factor(project.categories)
    in_store_rate = min(max(BASE_IN_STORE_CONVERSION_RATE * category_factor, 0.0), 1.0)
    in_store_customers = exposure * in_store_rate

    subsidy = PLATFORM_SUBSIDY_RATE
    elasticity = PRICE_ELASTICITY_COEFFICIENT
    price_uplift = 1.0 + elasticity * subsidy
    order_rate = min(max(float(project.conversion_rate), 0.0) * price_uplift, 1.0)

    predicted_orders = in_store_customers * order_rate
    effective_price = float(project.avg_item_price) * (1.0 - subsidy)
    curves = build_order_volume_curves(predicted_orders)

    return {
        "exposure_base_factor": location_factor,
        "exposure_customers": round(exposure, 2),
        "category_influence_factor": round(category_factor, 4),
        "in_store_conversion_rate": round(in_store_rate, 4),
        "order_conversion_rate": round(order_rate, 4),
        "subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "predicted_daily_orders": round(predicted_orders, 2),
        "avg_item_price": round(effective_price, 2),
        "order_volume_curves": curves,
    }
