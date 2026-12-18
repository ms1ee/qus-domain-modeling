"""Three-tier order volume forecasting engine."""
from __future__ import annotations

from typing import Dict

from ..core.project_models import Project
from .time_series import build_demand_curves

BASE_ORDER_CONVERSION_RATE = 0.85
MAX_ORDER_CONVERSION_RATE = 0.99
DEFAULT_LOCATION_FACTOR = 1.0
LOCATION_FACTORS: Dict[str, float] = {
    "transport": 1.25,
    "commercial": 1.20,
    "tourist": 1.15,
    "university": 1.10,
    "mixed": 1.05,
    "office": 1.00,
    "residential": 0.90,
}


def clamp(value: float, low: float, high: float) -> float:
    """Clamp a value into [low, high]."""
    return max(low, min(high, value))


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = (business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def calculate_category_match(categories: Dict[str, float], influence_factor: float) -> float:
    """Category match factor: a balanced, diversified menu matches customers best.

    The dominant category share is best near 40% and four meaningful
    categories (share >= 10%) give full diversity credit. The result is scaled
    by the user-adjustable category influence factor.
    """
    if not categories:
        return clamp(0.8 * influence_factor, 0.0, 2.0)
    proportions = [max(0.0, float(v)) for v in categories.values()]
    total = sum(proportions)
    if total <= 0:
        return clamp(0.8 * influence_factor, 0.0, 2.0)
    shares = [p / total for p in proportions]
    dominant = max(shares)
    meaningful = sum(1 for s in shares if s >= 0.10)
    dominance_score = clamp(1.0 - abs(dominant - 0.40) / 0.40, 0.0, 1.0)
    diversity_score = min(meaningful, 4) / 4.0
    base_match = 0.8 + 0.2 * (0.5 * dominance_score + 0.5 * diversity_score)
    return clamp(base_match * influence_factor, 0.0, 2.0)


def subsidized_unit_price(avg_item_price: float, subsidy_rate: float) -> float:
    """Customer unit price after the platform subsidy discount."""
    return avg_item_price * (1.0 - subsidy_rate)


def order_conversion_rate(subsidy_rate: float, elasticity: float) -> float:
    """Order conversion rate with price elasticity response to the subsidy.

    A price reduction of ``subsidy_rate`` raises demand by
    ``elasticity * subsidy_rate`` (constant elasticity approximation).
    """
    uplift = elasticity * subsidy_rate
    return clamp(BASE_ORDER_CONVERSION_RATE * (1.0 + uplift), 0.0, MAX_ORDER_CONVERSION_RATE)


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders via exposure, in-store and order conversion.

    ``avg_item_price`` in the returned dictionary is the customer unit price
    after the platform subsidy, the same value used by the cost analysis.
    """
    location = get_location_factor(project.business_circle_type)
    category_match = calculate_category_match(project.categories, project.category_influence_factor)

    exposure = project.daily_customers * location
    in_store_rate = clamp(project.conversion_rate * category_match, 0.0, 1.0)
    order_rate = order_conversion_rate(project.platform_subsidy_rate, project.price_elasticity)
    predicted_orders = exposure * in_store_rate * order_rate
    unit_price = subsidized_unit_price(project.avg_item_price, project.platform_subsidy_rate)

    return {
        "exposure_count": exposure,
        "location_factor": location,
        "in_store_conversion_rate": in_store_rate,
        "category_match_factor": category_match,
        "category_influence_factor": project.category_influence_factor,
        "order_conversion_rate": order_rate,
        "subsidy_rate": project.platform_subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "avg_item_price": unit_price,
        "customer_unit_price": unit_price,
        "predicted_daily_orders": predicted_orders,
        "demand_curves": build_demand_curves(predicted_orders),
    }
