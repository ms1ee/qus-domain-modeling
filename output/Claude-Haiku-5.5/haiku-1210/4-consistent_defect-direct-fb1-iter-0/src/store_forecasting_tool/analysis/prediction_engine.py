"""Two-tier order volume forecasting engine.

Conversion chain:
    exposure (location factor x potential customers)
      -> in-store conversion (conversion rate x category match x category influence)
      -> order conversion (base order conversion x price elasticity effect of subsidy)
"""
from __future__ import annotations

from ..core.project_models import Project
from ..core.settings import FORECAST_SETTINGS
from .time_series import DAY_NAMES, decompose_weekly_pattern

LOCATION_FACTORS: dict[str, float] = {
    "business district": 1.20,
    "cbd": 1.20,
    "office": 1.10,
    "commercial": 1.10,
    "mall": 1.12,
    "transport hub": 1.15,
    "tourist": 1.15,
    "university": 1.05,
    "school": 1.00,
    "community": 0.95,
    "residential": 0.95,
}

CITY_TIER_FACTORS: dict[str, float] = {
    "beijing": 1.05,
    "shanghai": 1.08,
    "shenzhen": 1.08,
    "guangzhou": 1.06,
    "chengdu": 1.04,
    "hangzhou": 1.04,
}


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def location_factor(business_circle_type: str, city: str = "") -> float:
    """Exposure multiplier from business district type and city tier."""
    key = (business_circle_type or "").strip().lower()
    base = LOCATION_FACTORS.get(key, 1.0)
    city_factor = CITY_TIER_FACTORS.get((city or "").strip().lower(), 1.0)
    return base * city_factor


def category_match_factor(categories: dict[str, float]) -> float:
    """Category match multiplier in [0.9, 1.1] based on category balance.

    A balanced three-level category mix (low Herfindahl concentration) matches
    diverse customer demand better than a single dominant category.
    """
    values = [float(v) for v in categories.values() if float(v) > 0]
    if not values:
        return 1.0
    if len(values) == 1:
        return 0.9
    total = sum(values)
    shares = [v / total for v in values]
    hhi = sum(s * s for s in shares)
    n = len(shares)
    max_diversity = 1.0 - 1.0 / n
    balance = _clamp((1.0 - hhi) / max_diversity, 0.0, 1.0)
    return 0.9 + 0.2 * balance


def predict_daily_orders(project: Project) -> dict:
    """Forecast daily order volume and its weekday/weekend/holiday fluctuation.

    Returns:
        dict with (among others) keys:
            predicted_daily_orders - average daily orders across a week
            effective_unit_price   - customer unit price after platform subsidy
            weekday_orders, weekend_orders, holiday_orders
            fluctuation_curve      - {day name: orders}
    """
    settings = FORECAST_SETTINGS

    loc = location_factor(project.business_circle_type, project.city)
    exposure = max(float(project.daily_customers), 0.0) * loc

    cat_match = category_match_factor(project.categories)
    in_store_rate = _clamp(
        float(project.conversion_rate) * cat_match * settings.category_influence,
        0.0,
        1.0,
    )

    subsidy = _clamp(float(settings.platform_subsidy_rate), 0.0, 0.9)
    price_multiplier = 1.0 + settings.price_elasticity * subsidy
    order_conversion = _clamp(settings.base_order_conversion * price_multiplier, 0.0, 1.0)

    avg_orders = exposure * in_store_rate * order_conversion
    effective_price = float(project.avg_item_price) * (1.0 - subsidy)

    pattern = decompose_weekly_pattern()
    day_factors = pattern["day_factors"]
    holiday_factor = pattern["holiday_factor"]

    curve = {name: avg_orders * f for name, f in zip(DAY_NAMES, day_factors)}

    return {
        "exposure": exposure,
        "location_factor": loc,
        "category_match_factor": cat_match,
        "category_influence": settings.category_influence,
        "in_store_conversion_rate": in_store_rate,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": settings.price_elasticity,
        "price_volume_multiplier": price_multiplier,
        "order_conversion_rate": order_conversion,
        "predicted_daily_orders": avg_orders,
        "original_unit_price": float(project.avg_item_price),
        "effective_unit_price": effective_price,
        "weekday_orders": avg_orders * pattern["weekday_factor"],
        "weekend_orders": avg_orders * pattern["weekend_factor"],
        "holiday_factor": holiday_factor,
        "holiday_orders": avg_orders * holiday_factor,
        "fluctuation_curve": curve,
    }
