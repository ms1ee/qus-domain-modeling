"""Three-tier order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

from ..core.project_models import Project, simulation_settings
from .time_series import build_fluctuation_curves

# Location factors applied to exposure, keyed by business circle type.
LOCATION_FACTORS = {
    "commercial": 1.15,
    "office": 1.05,
    "residential": 1.0,
    "campus": 0.95,
    "tourist": 1.2,
    "transport hub": 1.25,
}
MISSING_COORDINATE_FACTOR = 0.9
BASE_ORDER_CONVERSION = 0.8
CATEGORY_MATCH_BASE = 0.8
CATEGORY_MATCH_SPAN = 0.4


def location_factor(project: Project) -> float:
    """Exposure multiplier from the business circle type and coordinate availability."""
    key = str(project.business_circle_type).strip().lower()
    factor = LOCATION_FACTORS.get(key, 1.0)
    if float(project.longitude) == 0 and float(project.latitude) == 0:
        factor *= MISSING_COORDINATE_FACTOR
    return factor


def category_diversity(project: Project) -> float:
    """Normalised diversity (0..1) of the category mix based on the Herfindahl index."""
    shares = list(project.normalized_categories().values())
    n = len(shares)
    if n <= 1:
        return 0.0
    hhi = sum(s * s for s in shares)
    return (1.0 - hhi) / (1.0 - 1.0 / n)


def category_match_factor(project: Project, influence: float) -> float:
    """In-store conversion multiplier from category match and the influence factor."""
    return (CATEGORY_MATCH_BASE + CATEGORY_MATCH_SPAN * category_diversity(project)) * influence


def subsidy_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand multiplier from a platform subsidy using a constant-elasticity model.

    The subsidy lowers the customer unit price by ``subsidy_rate``; demand changes
    by ``(1 - subsidy_rate) ** (-elasticity)``.
    """
    if not 0.0 <= subsidy_rate < 1.0:
        raise ValueError("platform subsidy rate must be in [0, 1)")
    return (1.0 - subsidy_rate) ** (-elasticity)


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and time-period fluctuation curves for a project."""
    settings = simulation_settings

    loc = location_factor(project)
    exposure = float(project.daily_customers) * loc

    category_match = category_match_factor(project, settings.category_influence_factor)
    in_store_conversion = min(1.0, float(project.conversion_rate) * category_match)

    subsidy = settings.platform_subsidy_rate
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)
    demand_multiplier = subsidy_demand_multiplier(subsidy, settings.price_elasticity)
    order_conversion = min(1.0, BASE_ORDER_CONVERSION * demand_multiplier)

    predicted_daily_orders = exposure * in_store_conversion * order_conversion
    curves = build_fluctuation_curves(predicted_daily_orders)

    return {
        "exposure": exposure,
        "location_factor": loc,
        "category_diversity": category_diversity(project),
        "category_match": category_match,
        "in_store_conversion": in_store_conversion,
        "order_conversion": order_conversion,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": settings.price_elasticity,
        "category_influence_factor": settings.category_influence_factor,
        "demand_multiplier": demand_multiplier,
        "customer_unit_price": customer_unit_price,
        "predicted_daily_orders": predicted_daily_orders,
        "weekday_orders": float(curves["weekday_orders"]),
        "weekend_orders": float(curves["weekend_orders"]),
        "holiday_orders": float(curves["holiday_orders"]),
        "weekday_factor": float(curves["weekday_factor"]),
        "weekend_factor": float(curves["weekend_factor"]),
        "holiday_factor": float(curves["holiday_factor"]),
        "day_of_week_factors": list(curves["day_of_week_factors"]),
        "monthly_curve": list(curves["monthly_curve"]),
    }
