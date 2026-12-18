"""Order volume forecasting engine.

Conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity under platform subsidy)
"""

from __future__ import annotations

from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    Project,
)
from .time_series import build_period_curves

ORDER_CONVERSION_BASE = 0.30
MAX_SUBSIDY_RATE = 0.5

# Location factors keyed by keywords found in the business district type.
LOCATION_FACTORS = {
    "transport": 1.25,
    "station": 1.25,
    "mall": 1.20,
    "commercial": 1.20,
    "tourist": 1.15,
    "office": 1.10,
    "university": 1.05,
    "campus": 1.05,
    "mixed": 1.00,
    "residential": 0.95,
    "community": 0.95,
}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    text = str(business_circle_type).lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in text:
            return factor
    return 1.0


def compute_category_match(categories: dict) -> float:
    """Category match factor: a more diversified mix matches demand better."""
    ratios = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(ratios)
    if total <= 0:
        return 1.0
    shares = [r / total for r in ratios]
    concentration = sum(s * s for s in shares)
    diversity = 1.0 - concentration
    return _clamp(0.85 + 0.3 * diversity, 0.7, 1.2)


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and related forecasting details."""
    subsidy = _clamp(
        float(getattr(project, "platform_subsidy_rate", DEFAULT_SUBSIDY_RATE)), 0.0, MAX_SUBSIDY_RATE
    )
    elasticity = float(getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY))
    category_influence = float(
        getattr(project, "category_influence_factor", DEFAULT_CATEGORY_INFLUENCE)
    )

    location_factor = get_location_factor(project.business_circle_type)
    exposure = max(project.daily_customers, 0.0) * location_factor

    category_match = compute_category_match(project.categories)
    in_store_conversion = _clamp(project.conversion_rate * category_match, 0.0, 1.0)

    subsidy_uplift = 1.0 + elasticity * subsidy
    order_conversion = _clamp(ORDER_CONVERSION_BASE * subsidy_uplift, 0.0, 1.0)

    predicted_orders = exposure * in_store_conversion * order_conversion * category_influence
    effective_price = project.avg_item_price * (1.0 - subsidy)
    period_curves = build_period_curves(predicted_orders)

    return {
        "exposure_customers": round(exposure, 2),
        "location_factor": location_factor,
        "category_match": round(category_match, 4),
        "in_store_conversion_rate": round(in_store_conversion, 4),
        "order_conversion_rate": round(order_conversion, 4),
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "subsidy_demand_uplift": round(subsidy_uplift, 4),
        "category_influence_factor": category_influence,
        "effective_unit_price": round(effective_price, 2),
        "predicted_daily_orders": float(predicted_orders),
        "period_orders": {
            "weekday": period_curves["weekday"],
            "weekend": period_curves["weekend"],
            "holiday": period_curves["holiday"],
        },
        "weekly_order_curve": period_curves["weekly_curve"],
        "seasonal_components": period_curves["seasonal_components"],
    }
