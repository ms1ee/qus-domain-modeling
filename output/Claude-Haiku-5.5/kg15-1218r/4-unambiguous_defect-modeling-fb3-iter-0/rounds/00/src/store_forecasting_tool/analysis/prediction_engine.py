"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy).
"""

from __future__ import annotations

import math
from typing import Any, Dict

from ..core.project_models import Project
from .time_series import build_volume_curves

LOCATION_EXPOSURE_RATES: Dict[str, float] = {
    "commercial": 0.85,
    "business district": 0.85,
    "office": 0.80,
    "residential": 0.70,
    "community": 0.70,
    "campus": 0.75,
    "tourist": 0.90,
    "transport hub": 0.90,
    "other": 0.60,
}
DEFAULT_EXPOSURE_RATE = 0.60
BASE_ORDER_CONVERSION_RATE = 0.75
CATEGORY_MATCH_BASE = 0.85
CATEGORY_MATCH_DIVERSITY_WEIGHT = 0.30


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def estimate_exposure_rate(business_circle_type: str) -> float:
    """Exposure rate based on the business district type."""
    key = (business_circle_type or "").strip().lower()
    return LOCATION_EXPOSURE_RATES.get(key, DEFAULT_EXPOSURE_RATE)


def estimate_category_match(categories: Dict[str, float]) -> float:
    """Category match multiplier in [0.85, 1.15] based on category diversity.

    Uses normalized Shannon entropy of the category proportions: a balanced menu
    matches more in-store demand than a single-category menu.
    """
    values = [float(v) for v in categories.values() if float(v) > 0]
    if len(values) <= 1:
        return CATEGORY_MATCH_BASE
    total = sum(values)
    probabilities = [v / total for v in values]
    entropy = -sum(p * math.log(p) for p in probabilities)
    normalized = entropy / math.log(len(probabilities))
    return CATEGORY_MATCH_BASE + CATEGORY_MATCH_DIVERSITY_WEIGHT * normalized


def adjusted_unit_price(avg_item_price: float, subsidy_rate: float) -> float:
    """Customer unit price after the platform subsidy discount."""
    return avg_item_price * (1.0 - subsidy_rate)


def price_volume_uplift(subsidy_rate: float, elasticity: float) -> float:
    """Volume uplift from the price reduction: 1 + elasticity * price change."""
    return 1.0 + elasticity * subsidy_rate


def estimate_order_conversion(subsidy_rate: float, elasticity: float) -> float:
    """Order conversion rate adjusted for price sensitivity."""
    return _clamp(BASE_ORDER_CONVERSION_RATE * price_volume_uplift(subsidy_rate, elasticity))


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and related intermediate values.

    Returns a dict with: exposure_rate, exposed_customers, category_match_score,
    in_store_conversion_rate, order_conversion_rate, price_volume_uplift,
    predicted_daily_orders, adjusted_unit_price, platform_subsidy_rate,
    price_elasticity, category_influence, volume_curves (period -> 24 hourly values).
    """
    exposure = estimate_exposure_rate(project.business_circle_type)
    exposed = max(0.0, float(project.daily_customers)) * exposure
    category_match = estimate_category_match(project.categories)
    in_store = _clamp(float(project.conversion_rate) * category_match)
    uplift = price_volume_uplift(project.platform_subsidy_rate, project.price_elasticity)
    order_conversion = estimate_order_conversion(project.platform_subsidy_rate, project.price_elasticity)
    daily_orders = exposed * in_store * order_conversion * float(project.category_influence)
    price = adjusted_unit_price(float(project.avg_item_price), float(project.platform_subsidy_rate))
    curves = build_volume_curves(daily_orders)

    return {
        "exposure_rate": exposure,
        "exposed_customers": exposed,
        "category_match_score": category_match,
        "in_store_conversion_rate": in_store,
        "order_conversion_rate": order_conversion,
        "price_volume_uplift": uplift,
        "predicted_daily_orders": daily_orders,
        "adjusted_unit_price": price,
        "platform_subsidy_rate": float(project.platform_subsidy_rate),
        "price_elasticity": float(project.price_elasticity),
        "category_influence": float(project.category_influence),
        "volume_curves": {c.period_type: list(c.order_volumes) for c in curves},
    }
