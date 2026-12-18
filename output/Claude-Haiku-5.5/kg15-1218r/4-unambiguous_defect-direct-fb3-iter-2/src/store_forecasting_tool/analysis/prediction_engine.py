"""Three-tier order volume forecasting engine.

exposure (location) -> in-store conversion (category match)
-> order conversion (price sensitivity with platform subsidy).
"""

from __future__ import annotations

import math
from typing import Dict, Mapping

from ..core.project_models import Project
from .time_series import decompose_period_orders

LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.15,
    "office": 1.10,
    "residential": 0.95,
    "community": 0.90,
    "university": 1.05,
    "tourist": 1.20,
    "transport_hub": 1.25,
    "mixed": 1.00,
}
BASE_ORDER_CONVERSION = 0.85
MAX_ORDER_CONVERSION = 0.98
MAX_SUBSIDY_RATE = 0.50


def normalize_key(text: str) -> str:
    return str(text).strip().lower().replace(" ", "_").replace("-", "_")


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    return LOCATION_FACTORS.get(normalize_key(business_circle_type), 1.0)


def category_match_factor(categories: Mapping[str, float]) -> float:
    """Category match multiplier in [0.90, 1.10] based on menu balance (evenness)."""
    shares = [float(v) for v in categories.values() if float(v) > 0]
    if len(shares) <= 1:
        return 0.90
    total = sum(shares)
    probabilities = [s / total for s in shares]
    entropy = -sum(p * math.log(p) for p in probabilities)
    evenness = entropy / math.log(len(probabilities))
    return 0.90 + 0.20 * evenness


def price_sensitivity(project: Project) -> Dict[str, float]:
    """Apply the platform subsidy to the unit price and derive order conversion.

    Price elasticity model: demand change = -elasticity * relative price change.
    A subsidy lowers the customer unit price, raising demand.
    """
    subsidy = min(max(float(project.subsidy_rate), 0.0), MAX_SUBSIDY_RATE)
    base_price = float(project.avg_item_price)
    adjusted_price = base_price * (1.0 - subsidy)
    if base_price > 0:
        price_change = (adjusted_price - base_price) / base_price
    else:
        price_change = 0.0
    demand_multiplier = max(0.0, 1.0 - float(project.price_elasticity) * price_change)
    order_conversion = min(MAX_ORDER_CONVERSION, BASE_ORDER_CONVERSION * demand_multiplier)
    return {
        "subsidy_rate": subsidy,
        "adjusted_price": adjusted_price,
        "demand_multiplier": demand_multiplier,
        "order_conversion": order_conversion,
    }


def predict_daily_orders(project: Project) -> Dict[str, object]:
    """Predict average daily orders and supporting intermediate values."""
    loc = location_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * loc

    match = category_match_factor(project.categories)
    in_store_conversion = min(1.0, max(0.0, float(project.conversion_rate) * match))

    pricing = price_sensitivity(project)
    influence = max(0.0, float(project.category_influence))

    daily_orders = (exposure * in_store_conversion
                    * pricing["order_conversion"] * influence)
    period_orders = decompose_period_orders(daily_orders)

    return {
        "exposure": exposure,
        "location_factor": loc,
        "category_match": match,
        "in_store_conversion": in_store_conversion,
        "order_conversion": pricing["order_conversion"],
        "subsidy_rate": pricing["subsidy_rate"],
        "adjusted_price": pricing["adjusted_price"],
        "demand_multiplier": pricing["demand_multiplier"],
        "category_influence": influence,
        "predicted_daily_orders": daily_orders,
        "period_orders": period_orders,
    }
