"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity after platform subsidy).
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple

from ..core.benchmarks import (
    BASE_ORDER_CONVERSION,
    DEFAULT_WEEKLY_PATTERN,
    IDEAL_CATEGORY_DIVERSITY,
    LOCATION_FACTORS,
    MAX_ORDER_CONVERSION,
    WEEKLY_PATTERNS,
)
from ..core.project_models import Project
from .time_series import weekly_fluctuation_curves


def _match_key(text: str, mapping: Dict[str, Any]) -> Optional[str]:
    lowered = (text or "").lower()
    for key in mapping:
        if key in lowered:
            return key
    return None


def calculate_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business circle type."""
    key = _match_key(business_circle_type, LOCATION_FACTORS)
    return float(LOCATION_FACTORS[key]) if key else 1.0


def calculate_category_match(categories: Dict[str, float]) -> float:
    """Category match score in [0, 1] based on the diversity of the category mix."""
    shares = [v for v in categories.values() if v > 0]
    total = sum(shares)
    if len(shares) <= 1 or total <= 0:
        diversity = 0.0
    else:
        probs = [s / total for s in shares]
        entropy = -sum(p * math.log(p) for p in probs)
        diversity = entropy / math.log(len(probs))
    match = 1.0 - abs(diversity - IDEAL_CATEGORY_DIVERSITY) / IDEAL_CATEGORY_DIVERSITY
    return max(0.0, min(1.0, match))


def calculate_price_multiplier(subsidy_rate: float, price_elasticity: float) -> float:
    """Demand multiplier from a platform subsidy lowering the customer unit price.

    Constant-elasticity model: demand ~ price^(-elasticity).
    """
    if subsidy_rate >= 1.0:
        raise ValueError("subsidy_rate must be below 1")
    return (1.0 - subsidy_rate) ** (-price_elasticity)


def _weekly_pattern(business_circle_type: str) -> Tuple[list, str]:
    key = _match_key(business_circle_type, WEEKLY_PATTERNS)
    if key:
        return list(WEEKLY_PATTERNS[key]), key
    return list(DEFAULT_WEEKLY_PATTERN), "default"


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and period-specific order volume curves."""
    location_factor = calculate_location_factor(project.business_circle_type)
    category_match = calculate_category_match(project.categories)

    # Tier 1: exposure based on location
    exposure = project.daily_customers * location_factor

    # Tier 2: in-store conversion based on category match
    in_store_factor = 0.8 + 0.4 * category_match
    in_store_rate = max(0.0, min(1.0, project.conversion_rate * in_store_factor))

    # Tier 3: order conversion based on price sensitivity (platform subsidy)
    price_multiplier = calculate_price_multiplier(project.subsidy_rate, project.price_elasticity)
    order_rate = min(MAX_ORDER_CONVERSION, BASE_ORDER_CONVERSION * price_multiplier)

    category_factor = float(project.category_influence_factor)
    predicted = exposure * in_store_rate * order_rate * category_factor

    pattern, pattern_source = _weekly_pattern(project.business_circle_type)
    curves = weekly_fluctuation_curves(predicted, pattern)

    return {
        "predicted_daily_orders": float(predicted),
        "exposure": float(exposure),
        "location_factor": float(location_factor),
        "category_match": float(category_match),
        "in_store_conversion_rate": float(in_store_rate),
        "subsidy_multiplier": float(price_multiplier),
        "order_conversion_rate": float(order_rate),
        "category_influence_factor": category_factor,
        "weekly_profile": curves["weekly_profile"],
        "weekly_order_volumes": curves["weekly_order_volumes"],
        "period_order_volumes": {
            "weekday": float(curves["weekday"]),
            "weekend": float(curves["weekend"]),
            "holiday": float(curves["holiday"]),
        },
        "weekly_pattern_source": pattern_source,
    }
