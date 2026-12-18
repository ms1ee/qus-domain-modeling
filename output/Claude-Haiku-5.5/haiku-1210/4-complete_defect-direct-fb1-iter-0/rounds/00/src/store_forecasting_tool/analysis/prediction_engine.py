"""Order volume forecasting: exposure -> in-store conversion -> order conversion, with seasonality."""

from __future__ import annotations

from ..core.project_models import Project
from .time_series import build_period_profile

BASE_ORDER_CONVERSION_RATE = 0.60
MAX_ORDER_CONVERSION_RATE = 0.95
DAYS_PER_YEAR = 365
HOLIDAY_DAYS_PER_YEAR = 10

# Exposure multipliers by business circle type (location factor)
LOCATION_FACTORS: dict[str, float] = {
    "core": 1.20,
    "mature": 1.00,
    "residential": 0.85,
    "office": 1.10,
    "campus": 0.95,
    "scenic": 1.05,
    "transport": 1.15,
    "other": 1.00,
}


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier for the business district type (unknown types default to 1.0)."""
    return LOCATION_FACTORS.get(str(business_circle_type).strip().lower(), 1.0)


def category_match_factor(categories: dict[str, float], influence: float) -> float:
    """Category match multiplier: richer, more balanced menus convert better.

    The diversity index is 1 - HHI normalised to [0, 1]; the factor ranges from
    0.9 * influence (single category) to 1.1 * influence (perfectly balanced menu).
    """
    total = sum(categories.values())
    if total <= 0 or len(categories) == 0:
        return 0.9 * influence
    shares = [value / total for value in categories.values()]
    hhi = sum(share * share for share in shares)
    count = len(shares)
    if count > 1:
        diversity = (1.0 - hhi) / (1.0 - 1.0 / count)
    else:
        diversity = 0.0
    diversity = min(max(diversity, 0.0), 1.0)
    return influence * (0.9 + 0.2 * diversity)


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and related conversion metrics for a project."""
    location = location_factor(project.business_circle_type)
    exposure = project.daily_customers * location

    category_factor = category_match_factor(project.categories, project.category_influence_factor)
    instore_rate = min(1.0, project.conversion_rate * category_factor)

    subsidy = project.platform_subsidy_rate
    elasticity = project.price_elasticity
    order_rate = min(MAX_ORDER_CONVERSION_RATE, BASE_ORDER_CONVERSION_RATE * (1.0 + elasticity * subsidy))
    customer_unit_price = project.avg_item_price * (1.0 - subsidy)

    base_daily_orders = exposure * instore_rate * order_rate

    profile = build_period_profile()
    weekday = profile["weekday"]
    weekend = profile["weekend"]
    holiday = profile["holiday"]
    weekly_average = (5.0 * weekday + 2.0 * weekend) / 7.0
    regular_share = (DAYS_PER_YEAR - HOLIDAY_DAYS_PER_YEAR) / DAYS_PER_YEAR
    seasonal_multiplier = regular_share * weekly_average + (HOLIDAY_DAYS_PER_YEAR / DAYS_PER_YEAR) * holiday
    predicted_daily_orders = base_daily_orders * seasonal_multiplier

    labels = profile["daily_labels"]
    weekly_curve = {label: base_daily_orders * factor for label, factor in zip(labels, profile["daily_curve"])}

    return {
        "exposure": exposure,
        "location_factor": location,
        "category_match_factor": category_factor,
        "instore_conversion_rate": instore_rate,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "order_conversion_rate": order_rate,
        "customer_unit_price": customer_unit_price,
        "base_daily_orders": base_daily_orders,
        "period_factors": {
            "weekday": weekday,
            "weekend": weekend,
            "holiday": holiday,
        },
        "weekly_order_curve": weekly_curve,
        "predicted_daily_orders": predicted_daily_orders,
        "weekday_daily_orders": base_daily_orders * weekday,
        "weekend_daily_orders": base_daily_orders * weekend,
        "holiday_daily_orders": base_daily_orders * holiday,
    }
