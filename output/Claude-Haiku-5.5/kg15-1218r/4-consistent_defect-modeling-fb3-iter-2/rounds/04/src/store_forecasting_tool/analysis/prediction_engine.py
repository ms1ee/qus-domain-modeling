"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

from typing import Any, Dict, Mapping

from ..core.project_models import Project
from .time_series import build_fluctuation_curves

BASE_ORDER_CONVERSION = 0.6
MAX_ORDER_CONVERSION = 0.95

LOCATION_EXPOSURE_FACTORS: Mapping[str, float] = {
    "commercial": 1.2,
    "business district": 1.2,
    "cbd": 1.2,
    "office": 1.1,
    "residential": 0.9,
    "university": 1.15,
    "tourist": 1.1,
    "transport hub": 1.25,
    "mixed": 1.0,
}


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(business_circle_type or "").strip().lower()
    return LOCATION_EXPOSURE_FACTORS.get(key, 1.0)


def category_match_score(categories: Mapping[str, float]) -> float:
    """Category match factor: a more diversified menu matches more customer needs."""
    total = sum(max(0.0, float(v)) for v in categories.values())
    if total <= 0:
        return 0.5
    shares = [max(0.0, float(v)) / total for v in categories.values()]
    diversity = 1.0 - sum(share * share for share in shares)
    score = 0.8 + 0.4 * diversity
    return min(1.2, max(0.5, score))


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Predict average daily orders and the supporting conversion chain."""
    subsidy_rate = float(project.platform_subsidy_rate)
    elasticity = float(project.price_elasticity)
    influence = float(project.category_influence_factor)

    location_factor = location_exposure_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * location_factor

    category_match = category_match_score(project.categories)
    in_store_rate = min(1.0, float(project.conversion_rate) * category_match * influence)

    # Platform subsidy lowers the customer unit price; price elasticity converts
    # the price reduction into a demand lift.
    effective_price = float(project.avg_item_price) * (1.0 - subsidy_rate)
    price_lift = elasticity * subsidy_rate
    order_conversion = min(MAX_ORDER_CONVERSION, BASE_ORDER_CONVERSION * (1.0 + price_lift))

    predicted_orders = exposure * in_store_rate * order_conversion
    curves = build_fluctuation_curves(predicted_orders)

    return {
        "exposure": exposure,
        "location_factor": location_factor,
        "category_match": category_match,
        "category_influence_factor": influence,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_conversion,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": elasticity,
        "price_lift": price_lift,
        "effective_price": effective_price,
        "predicted_daily_orders": predicted_orders,
        "fluctuation_curves": curves,
    }
