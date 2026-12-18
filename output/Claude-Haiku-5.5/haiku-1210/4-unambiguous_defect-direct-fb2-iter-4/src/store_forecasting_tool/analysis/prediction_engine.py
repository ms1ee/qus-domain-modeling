"""Three-tier order volume forecasting engine."""
from __future__ import annotations

from ..core.project_models import Project
from .time_series import build_weekly_profile

BASE_IN_STORE_RATE = 0.6
IN_STORE_RATE_BOUNDS = (0.05, 0.95)
DEFAULT_LOCATION_FACTOR = 1.0
LOCATION_FACTORS = {
    "core commercial": 1.30,
    "commercial": 1.25,
    "transport hub": 1.25,
    "tourist": 1.20,
    "office": 1.15,
    "campus": 1.10,
    "residential": 1.00,
    "suburban": 0.85,
}


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(business_circle_type or "").strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def normalized_categories(categories: dict) -> dict:
    """Return category shares summing to one (positive entries only)."""
    positive = {str(k): float(v) for k, v in categories.items() if float(v) > 0}
    total = sum(positive.values())
    if total <= 0:
        return {}
    return {k: v / total for k, v in positive.items()}


def category_diversity(categories: dict) -> float:
    """Normalised category diversity in [0, 1] (1 - HHI, rescaled by its maximum)."""
    shares = normalized_categories(categories)
    count = len(shares)
    if count <= 1:
        return 0.0
    hhi = sum(share * share for share in shares.values())
    maximum = 1.0 - 1.0 / count
    return clamp((1.0 - hhi) / maximum, 0.0, 1.0)


def category_match_factor(categories: dict) -> float:
    """Category match multiplier for in-store conversion (0.85 to 1.15)."""
    return 0.85 + 0.30 * category_diversity(categories)


def predict_daily_orders(project: Project) -> dict:
    """Forecast daily orders via exposure -> in-store conversion -> order conversion.

    Platform subsidies lower the customer unit price by ``platform_subsidy_rate``;
    demand responds through the price elasticity coefficient:
    demand_uplift = 1 + elasticity * subsidy_rate.
    """
    subsidy = clamp(float(project.platform_subsidy_rate), 0.0, 0.9)
    elasticity = max(0.0, float(project.price_elasticity))
    influence = max(0.0, float(project.category_influence_factor))

    # Tier 1: exposure from location factors
    loc = location_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * loc

    # Tier 2: in-store conversion from category match
    match = category_match_factor(project.categories)
    in_store_rate = clamp(BASE_IN_STORE_RATE * match * influence, *IN_STORE_RATE_BOUNDS)
    in_store_visitors = exposure * in_store_rate

    # Tier 3: order conversion from price sensitivity
    demand_uplift = 1.0 + elasticity * subsidy
    base_conversion = float(project.conversion_rate)
    order_rate = clamp(base_conversion * demand_uplift, 0.0, 1.0)

    predicted = in_store_visitors * order_rate
    original_price = float(project.avg_item_price)
    effective_price = original_price * (1.0 - subsidy)

    curves = build_weekly_profile(predicted)

    return {
        "exposure_customers": exposure,
        "location_factor": loc,
        "category_match_factor": match,
        "category_influence_factor": influence,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "demand_uplift": demand_uplift,
        "base_conversion_rate": base_conversion,
        "order_conversion_rate": order_rate,
        "predicted_daily_orders": predicted,
        "original_item_price": original_price,
        "avg_item_price": effective_price,
        "weekly_profile": curves["daily_profile"],
        "fluctuation_curves": curves["fluctuation_curves"],
        "seasonal_component": curves["seasonal_component"],
    }
