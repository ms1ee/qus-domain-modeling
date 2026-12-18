"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy).
"""

from __future__ import annotations

import math
from typing import Any, Dict

from ..core.project_models import Project
from .time_series import SIMULATION_DAYS, average_by_period, build_daily_series, stl_decompose

BASE_ORDER_CONVERSION = 0.45
MAX_ELASTICITY_UPLIFT = 0.5
DEFAULT_EXPOSURE_FACTOR = 1.0
LOCATION_EXPOSURE_FACTORS = {
    "commercial": 1.20,
    "office": 1.10,
    "university": 1.15,
    "residential": 0.90,
    "tourist": 1.25,
    "transport_hub": 1.30,
    "community": 0.95,
}


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(business_circle_type).strip().lower().replace(" ", "_")
    return LOCATION_EXPOSURE_FACTORS.get(key, DEFAULT_EXPOSURE_FACTOR)


def category_diversity(categories: Dict[str, float]) -> float:
    """Normalised Shannon entropy of category proportions (0 = single category, 1 = balanced)."""
    ratios = [value for value in categories.values() if value > 0]
    total = sum(ratios)
    if len(ratios) <= 1 or total <= 0:
        return 0.0
    probabilities = [ratio / total for ratio in ratios]
    entropy = -sum(p * math.log(p) for p in probabilities)
    return entropy / math.log(len(probabilities))


def category_match_factor(categories: Dict[str, float], category_influence_factor: float) -> float:
    """Category match multiplier applied to the in-store conversion stage."""
    diversity = category_diversity(categories)
    return (0.85 + 0.30 * diversity) * category_influence_factor


def in_store_conversion_rate(project: Project) -> float:
    """Stage 2: in-store conversion adjusted by category match."""
    rate = project.conversion_rate * category_match_factor(
        project.categories, project.category_influence_factor
    )
    return min(max(rate, 0.0), 1.0)


def order_conversion_rate(subsidy_rate: float, price_elasticity: float) -> float:
    """Stage 3: order conversion uplift from the subsidised price via elasticity.

    The price falls by subsidy_rate, so demand rises by elasticity * subsidy_rate
    (capped), which lifts the base order conversion rate.
    """
    uplift = min(price_elasticity * subsidy_rate, MAX_ELASTICITY_UPLIFT)
    return min(BASE_ORDER_CONVERSION * (1.0 + uplift), 1.0)


def customer_unit_price(avg_item_price: float, subsidy_rate: float) -> float:
    """Customer unit price after the platform subsidy is applied."""
    return avg_item_price * (1.0 - subsidy_rate)


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and the weekday/weekend/holiday volume curves."""
    exposure_factor = location_exposure_factor(project.business_circle_type)
    exposure = project.daily_customers * exposure_factor
    in_store = in_store_conversion_rate(project)
    order_conv = order_conversion_rate(project.subsidy_rate, project.price_elasticity)
    predicted_orders = exposure * in_store * order_conv
    unit_price = customer_unit_price(project.avg_item_price, project.subsidy_rate)

    fluctuation, labels = build_daily_series(predicted_orders, SIMULATION_DAYS)
    decomposition = stl_decompose(fluctuation, period=7)
    fitted = [t + s for t, s in zip(decomposition["trend"], decomposition["seasonal"])]
    period_averages = average_by_period(fitted, labels)
    for period, value in period_averages.items():
        if value == 0.0 and predicted_orders > 0:
            period_averages[period] = predicted_orders

    return {
        "location_exposure_factor": exposure_factor,
        "exposure_customers": exposure,
        "category_diversity": category_diversity(project.categories),
        "category_influence_factor": project.category_influence_factor,
        "in_store_conversion_rate": in_store,
        "order_conversion_rate": order_conv,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "customer_unit_price": unit_price,
        "predicted_daily_orders": predicted_orders,
        "period_average_orders": period_averages,
        "volume_curve_labels": labels,
        "fluctuation_curve": fluctuation,
        "decomposition": decomposition,
    }
