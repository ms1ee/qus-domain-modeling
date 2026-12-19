"""Three-stage order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy).
"""

from __future__ import annotations

import math
from typing import Dict

from .time_series import (build_history, decompose_series,
                          summarize_volume_curves)

LOCATION_FACTORS = (
    ("transport", 1.30),
    ("university", 1.25),
    ("commercial", 1.20),
    ("office", 1.15),
    ("tourist", 1.10),
    ("mixed", 1.05),
    ("residential", 0.95),
    ("community", 0.90),
)
DEFAULT_LOCATION_FACTOR = 1.0
BASE_ORDER_CONVERSION = 0.85
CATEGORY_MATCH_FLOOR = 0.85
CATEGORY_MATCH_SPAN = 0.30
DECOMPOSITION_METHOD = "STL-style seasonal-trend decomposition (period=7)"


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = str(business_circle_type).lower()
    for keyword, factor in LOCATION_FACTORS:
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_diversity(categories: Dict[str, float]) -> float:
    """Normalised Shannon entropy of category proportions, in [0, 1]."""
    props = [p for p in categories.values() if p > 0]
    if len(props) <= 1:
        return 0.0
    total = sum(props)
    probs = [p / total for p in props]
    entropy = -sum(p * math.log(p) for p in probs)
    return _clamp(entropy / math.log(len(probs)))


def category_match(categories: Dict[str, float]) -> float:
    """Multiplier applied to the in-store conversion rate."""
    return CATEGORY_MATCH_FLOOR + CATEGORY_MATCH_SPAN * category_diversity(categories)


def order_conversion_rate(subsidy_rate: float, price_elasticity: float) -> float:
    """Order conversion lifted by the price reduction from platform subsidy.

    Price falls by subsidy_rate; quantity responds by price_elasticity * subsidy_rate.
    """
    uplift = 1.0 + price_elasticity * subsidy_rate
    return _clamp(BASE_ORDER_CONVERSION * uplift)


def predict_daily_orders(project) -> dict:
    """Forecast average daily orders and the subsidised customer unit price."""
    location = location_factor(project.business_circle_type)
    exposure = project.daily_customers * location
    match = category_match(project.categories)
    in_store_rate = _clamp(project.conversion_rate * match)
    order_rate = order_conversion_rate(project.subsidy_rate, project.price_elasticity)
    daily_orders = exposure * in_store_rate * order_rate * project.category_influence
    customer_unit_price = project.avg_item_price * (1.0 - project.subsidy_rate)

    history = build_history(daily_orders)
    decomposition = decompose_series(history, period=7)
    curves = summarize_volume_curves(history, decomposition)

    conversion_stages = [
        {"stage_name": "exposure", "conversion_rate": round(location, 4),
         "basis_factor": "location factor of business district type"},
        {"stage_name": "in_store_conversion", "conversion_rate": round(in_store_rate, 4),
         "basis_factor": "category match (category diversity)"},
        {"stage_name": "order_conversion", "conversion_rate": round(order_rate, 4),
         "basis_factor": "price sensitivity (subsidy and elasticity)"},
    ]
    return {
        "location_factor": location,
        "exposure_customers": exposure,
        "category_match": match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "category_influence": project.category_influence,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "customer_unit_price": customer_unit_price,
        "predicted_daily_orders": daily_orders,
        "conversion_stages": conversion_stages,
        "volume_curves": curves,
        "decomposition_method": DECOMPOSITION_METHOD,
    }
