"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy).
"""

from __future__ import annotations

from typing import Any

from ..config import DEFAULT_CATEGORY_INFLUENCE
from .time_series import build_fluctuation_curves, period_average_orders

LOCATION_FACTORS: dict[str, float] = {
    "commercial": 1.20,
    "office": 1.10,
    "university": 1.15,
    "residential": 1.00,
    "community": 1.00,
    "tourist": 0.95,
    "transport hub": 1.25,
    "transit": 1.25,
    "mixed": 1.05,
}
ORDER_BASE_CONVERSION = 0.85
MAX_ORDER_CONVERSION = 0.95


def location_factor(business_circle_type: str) -> float:
    return LOCATION_FACTORS.get(str(business_circle_type).strip().lower(), 1.0)


def category_match_score(project: Any) -> float:
    """Proportion-weighted category influence; 1.0 under default influence factors."""
    categories = project.categories or {}
    total = sum(max(float(r), 0.0) for r in categories.values())
    if total <= 0:
        return 1.0
    influence = getattr(project, "category_influence", {}) or {}
    score = sum(
        max(float(r), 0.0) * float(influence.get(name, DEFAULT_CATEGORY_INFLUENCE))
        for name, r in categories.items()
    ) / total
    return max(score, 0.0)


def predict_daily_orders(project: Any) -> dict:
    subsidy_rate = float(project.subsidy_rate)
    elasticity = float(project.price_elasticity)

    lf = location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * lf

    match = category_match_score(project)
    in_store_rate = min(max(float(project.conversion_rate) * match, 0.0), 1.0)

    uplift = elasticity * subsidy_rate
    order_rate = min(ORDER_BASE_CONVERSION * (1.0 + uplift), MAX_ORDER_CONVERSION)

    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy_rate)
    average_daily_orders = exposure * in_store_rate * order_rate

    curves = build_fluctuation_curves(average_daily_orders)

    return {
        "average_daily_orders": average_daily_orders,
        "exposure_visitors": exposure,
        "location_factor": lf,
        "category_match_score": match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy_rate,
        "price_elasticity_coefficient": elasticity,
        "subsidy_demand_uplift": uplift,
        "customer_unit_price": customer_unit_price,
        "period_average_orders": period_average_orders(average_daily_orders),
        "conversion_stages": [
            {"stageName": "exposure", "stageOrder": 1,
             "conversionRate": lf, "basis": "location factor"},
            {"stageName": "in_store_conversion", "stageOrder": 2,
             "conversionRate": in_store_rate, "basis": "category match"},
            {"stageName": "order_conversion", "stageOrder": 3,
             "conversionRate": order_rate, "basis": "price sensitivity under platform subsidy"},
        ],
        "fluctuation_curves": curves,
        "model_type": "three-stage conversion chain with STL fluctuation decomposition",
    }
