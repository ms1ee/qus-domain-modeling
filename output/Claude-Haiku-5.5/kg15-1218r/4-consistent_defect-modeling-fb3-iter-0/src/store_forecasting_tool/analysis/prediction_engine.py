"""Order volume forecasting engine.

Chain: exposure prediction (location factor) -> in-store conversion
(category match) -> order conversion (platform subsidy with price elasticity).
"""

from __future__ import annotations

from typing import Any, Dict, Mapping

from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
)
from .time_series import generate_fluctuation_curves

BASE_VISIT_RATE = 0.30
CATEGORY_MATCH_BOUNDS = (0.8, 1.2)
MAX_ORDER_CONVERSION = 1.0
DEFAULT_LOCATION_FACTOR = 1.00

LOCATION_FACTORS = (
    ("scenic", 1.20),
    ("transport", 1.18),
    ("mall", 1.15),
    ("office", 1.10),
    ("school", 1.05),
    ("residential", 1.00),
    ("street", 1.00),
)


def location_factor(business_circle_type: str) -> float:
    """Return the exposure multiplier for a business district type."""
    key = (business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_FACTORS:
        if keyword in key:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match_score(
    categories: Mapping[str, float], influence: Mapping[str, float]
) -> float:
    """Weighted category influence score, bounded to a sensible range."""
    total = sum(max(float(share), 0.0) for share in categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(
        max(float(share), 0.0) * float(influence.get(name, DEFAULT_CATEGORY_INFLUENCE))
        for name, share in categories.items()
    ) / total
    low, high = CATEGORY_MATCH_BOUNDS
    return min(max(weighted, low), high)


def predict_daily_orders(project) -> Dict[str, Any]:
    """Forecast average daily orders and fluctuation curves for a project."""
    subsidy_rate = float(getattr(project, "subsidy_rate", DEFAULT_SUBSIDY_RATE))
    elasticity = float(getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY))
    influence = getattr(project, "category_influence", None) or {}

    # Stage 1: exposure prediction based on location factors
    factor = location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * factor

    # Stage 2: in-store conversion based on category match
    match = category_match_score(project.categories, influence)
    in_store_conversion = BASE_VISIT_RATE * match

    # Stage 3: order conversion based on price sensitivity
    adjusted_price = float(project.avg_item_price) * (1.0 - subsidy_rate)
    demand_uplift = max(0.0, 1.0 + elasticity * subsidy_rate)
    order_conversion = min(float(project.conversion_rate) * demand_uplift, MAX_ORDER_CONVERSION)

    daily_orders = exposure * in_store_conversion * order_conversion
    curves = generate_fluctuation_curves(daily_orders)

    return {
        "predicted_daily_orders": round(daily_orders, 2),
        "exposure": round(exposure, 2),
        "location_factor": factor,
        "category_match": round(match, 4),
        "in_store_conversion": round(in_store_conversion, 4),
        "order_conversion": round(order_conversion, 4),
        "subsidy_rate": subsidy_rate,
        "price_elasticity": elasticity,
        "demand_uplift": round(demand_uplift, 4),
        "adjusted_unit_price": round(adjusted_price, 2),
        "fluctuation_curves": curves,
    }
