"""Three-stage order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy).
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

from ..core.project_models import Project
from .time_series import decompose_order_fluctuation

BASE_ORDER_CONVERSION = 0.75
MAX_SUBSIDY_RATE = 0.99
DEFAULT_LOCATION_FACTOR = 0.25
LOCATION_FACTORS = (
    ("transport", 0.40),
    ("commercial", 0.35),
    ("tourist", 0.32),
    ("scenic", 0.32),
    ("office", 0.30),
    ("campus", 0.28),
    ("residential", 0.25),
)
CATEGORY_DIVERSITY_BENCHMARK = 0.60
CATEGORY_MATCH_SENSITIVITY = 0.5
CATEGORY_MATCH_BOUNDS = (0.8, 1.2)


def location_factor(business_circle_type: str) -> float:
    """Share of passing customers that are exposed to the store, by district type."""
    text = (business_circle_type or "").lower()
    for keyword, factor in LOCATION_FACTORS:
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match_factor(categories: Dict[str, float]) -> float:
    """Multiplier for in-store conversion based on category mix diversity.

    Simpson diversity (1 - sum p^2) above the benchmark lifts conversion; a
    concentrated menu lowers it. The result is clamped to CATEGORY_MATCH_BOUNDS.
    """
    values = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(values)
    if total <= 0:
        return 1.0
    diversity = 1.0 - sum((v / total) ** 2 for v in values)
    raw = 1.0 + CATEGORY_MATCH_SENSITIVITY * (diversity - CATEGORY_DIVERSITY_BENCHMARK)
    low, high = CATEGORY_MATCH_BOUNDS
    return min(max(raw, low), high)


def price_adjusted_metrics(project: Project) -> Tuple[float, float, float]:
    """Return (customer unit price, order conversion rate, demand multiplier).

    The platform subsidy lowers the customer unit price; under a price
    elasticity coefficient this raises demand by ``elasticity * subsidy``.
    """
    subsidy = min(max(float(project.platform_subsidy_rate), 0.0), MAX_SUBSIDY_RATE)
    elasticity = max(float(project.price_elasticity), 0.0)
    unit_price = float(project.avg_item_price) * (1.0 - subsidy)
    multiplier = 1.0 + elasticity * subsidy
    order_conversion = min(1.0, BASE_ORDER_CONVERSION * multiplier)
    return unit_price, order_conversion, multiplier


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and customer unit price for a project.

    Returns a dictionary including ``predicted_daily_orders`` (average daily
    orders), ``customer_unit_price``, the three conversion stages, period
    order volumes (weekday / weekend / holiday) and the daily order curve.
    """
    location = location_factor(project.business_circle_type)
    exposure = max(float(project.daily_customers), 0.0) * location

    match = category_match_factor(project.normalized_categories())
    in_store_rate = min(1.0, max(float(project.conversion_rate), 0.0) * match)

    unit_price, order_rate, multiplier = price_adjusted_metrics(project)
    influence = float(project.category_influence_factor)

    base_orders = max(exposure * in_store_rate * order_rate * influence, 0.0)
    period_orders, curve = decompose_order_fluctuation(base_orders, project.business_circle_type)

    return {
        "location_factor": location,
        "exposure_count": round(exposure, 4),
        "category_match_factor": round(match, 4),
        "in_store_conversion_rate": round(in_store_rate, 6),
        "order_conversion_rate": round(order_rate, 6),
        "price_demand_multiplier": round(multiplier, 6),
        "customer_unit_price": round(unit_price, 4),
        "platform_subsidy_rate": float(project.platform_subsidy_rate),
        "price_elasticity": float(project.price_elasticity),
        "category_influence_factor": influence,
        "predicted_daily_orders": round(base_orders, 4),
        "conversion_stages": [
            {"stage_name": "exposure", "conversion_rate": round(location, 6)},
            {"stage_name": "in_store", "conversion_rate": round(in_store_rate, 6)},
            {"stage_name": "order", "conversion_rate": round(order_rate, 6)},
        ],
        "period_daily_orders": {k: round(v, 4) for k, v in period_orders.items()},
        "period_fluctuation_factors": {
            k: (round(v / base_orders, 4) if base_orders > 0 else 1.0)
            for k, v in period_orders.items()
        },
        "daily_order_curve": [round(float(x), 2) for x in curve.tolist()],
    }
