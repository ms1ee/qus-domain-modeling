"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""
from __future__ import annotations

from typing import Dict

from ..core.project_models import Project
from .time_series import build_fluctuation_curves

# Exposure factors by business circle type (location factor).
EXPOSURE_FACTORS = {
    "commercial": 1.20,
    "tourist": 1.15,
    "transit": 1.15,
    "office": 1.10,
    "business": 1.10,
    "mixed": 1.05,
    "residential": 1.00,
    "campus": 0.95,
}
REFERENCE_PRICE = 35.0          # benchmark per-order price (CNY)
BASE_ORDER_CONVERSION = 0.85    # order conversion at benchmark price without subsidy
MIN_PRICE_INDEX = 0.6
MAX_PRICE_INDEX = 1.2


def _exposure_factor(business_circle_type: str) -> float:
    key = (business_circle_type or "").strip().lower()
    for name, factor in EXPOSURE_FACTORS.items():
        if name in key:
            return factor
    return 1.0


def _category_match_factor(categories: Dict[str, float]) -> float:
    """Category match factor in [0.9, 1.1] based on the diversity of the category mix."""
    shares = [v for v in categories.values() if v > 0]
    total = sum(shares)
    if total <= 0 or len(shares) < 2:
        return 0.9
    norm = [s / total for s in shares]
    hhi = sum(s * s for s in norm)
    diversity = (1.0 - hhi) / (1.0 - 1.0 / len(norm))
    return 0.9 + 0.2 * max(0.0, min(1.0, diversity))


def _price_index(effective_price: float) -> float:
    """Price sensitivity index: lower effective price than benchmark raises order conversion."""
    if effective_price <= 0:
        return MAX_PRICE_INDEX
    index = (REFERENCE_PRICE / effective_price) ** 0.5
    return max(MIN_PRICE_INDEX, min(MAX_PRICE_INDEX, index))


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders with the three-tier conversion model.

    Returns a dict with the intermediate factors, the subsidy-adjusted unit price,
    the predicted average daily orders and the weekday/weekend/holiday fluctuation curves.
    """
    exposure_factor = _exposure_factor(project.business_circle_type)
    exposed_customers = project.daily_customers * exposure_factor

    category_match = _category_match_factor(project.categories)
    in_store_conversion = min(
        1.0, project.conversion_rate * category_match * project.category_influence
    )

    subsidy_rate = project.platform_subsidy_rate
    subsidy_adjusted_price = project.avg_item_price * (1.0 - subsidy_rate)
    demand_uplift = 1.0 + project.price_elasticity * subsidy_rate
    order_conversion = min(
        1.0, BASE_ORDER_CONVERSION * demand_uplift * _price_index(subsidy_adjusted_price)
    )

    predicted_orders = exposed_customers * in_store_conversion * order_conversion
    curves = build_fluctuation_curves(predicted_orders)

    return {
        "exposure_factor": round(exposure_factor, 4),
        "exposed_customers": round(exposed_customers, 2),
        "category_match_factor": round(category_match, 4),
        "category_influence": project.category_influence,
        "in_store_conversion": round(in_store_conversion, 4),
        "subsidy_rate": subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "demand_uplift": round(demand_uplift, 4),
        "order_conversion": round(order_conversion, 4),
        "subsidy_adjusted_price": round(subsidy_adjusted_price, 2),
        "predicted_daily_orders": round(predicted_orders, 2),
        "weekday_curve": curves["weekday"],
        "weekend_curve": curves["weekend"],
        "holiday_curve": curves["holiday"],
        "weekly_curve": curves["weekly_curve"],
        "holiday_multiplier": curves["holiday_multiplier"],
    }
