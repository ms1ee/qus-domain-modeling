"""Order volume forecasting engine.

Chain: exposure prediction (location factors) -> in-store conversion
(category match) -> order conversion (price sensitivity to platform subsidy).
"""
from __future__ import annotations

from typing import Any, Dict

from ..core.project_models import Project
from .time_series import get_period_fluctuation_factors

BASE_ORDER_CONVERSION = 0.40
MAX_ORDER_CONVERSION = 0.95
DEFAULT_EXPOSURE_RATE = 0.25
EXPOSURE_RATE_BY_CIRCLE: Dict[str, float] = {
    "commercial": 0.35,
    "office": 0.30,
    "residential": 0.22,
    "campus": 0.28,
    "tourist": 0.32,
    "transport_hub": 0.38,
    "mixed": 0.28,
}
TIER1_CITIES = {"beijing", "shanghai", "guangzhou", "shenzhen"}
TIER1_CITY_BOOST = 1.10


def estimate_exposure_rate(project: Project) -> float:
    """Share of passing customers exposed to the store, from location factors."""
    circle = project.business_circle_type.strip().lower()
    base = EXPOSURE_RATE_BY_CIRCLE.get(circle, DEFAULT_EXPOSURE_RATE)
    boost = TIER1_CITY_BOOST if project.city.strip().lower() in TIER1_CITIES else 1.0
    return min(1.0, base * boost)


def estimate_category_match(project: Project) -> float:
    """In-store match factor from category diversity and the influence factor."""
    counts = [value for value in project.categories.values() if value > 0]
    total = sum(counts)
    n = len(counts)
    if n <= 1 or total <= 0:
        diversity = 0.0
    else:
        shares = [value / total for value in counts]
        simpson = 1.0 - sum(share * share for share in shares)
        max_simpson = 1.0 - 1.0 / n
        diversity = simpson / max_simpson if max_simpson > 0 else 0.0
    return project.category_influence_factor * (0.9 + 0.2 * diversity)


def estimate_order_conversion(project: Project) -> float:
    """Order conversion rate; subsidy-driven price cut raises demand via elasticity."""
    uplift = 1.0 + project.price_elasticity * project.platform_subsidy_rate
    return min(MAX_ORDER_CONVERSION, BASE_ORDER_CONVERSION * uplift)


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and period fluctuation volumes."""
    exposure_rate = estimate_exposure_rate(project)
    exposed_customers = project.daily_customers * exposure_rate
    category_match = estimate_category_match(project)
    in_store_rate = min(1.0, project.conversion_rate * category_match)
    order_rate = estimate_order_conversion(project)
    predicted = exposed_customers * in_store_rate * order_rate

    factors = get_period_fluctuation_factors()
    period_volumes = {period: predicted * factor for period, factor in factors.items()}
    customer_unit_price = project.avg_item_price * (1.0 - project.platform_subsidy_rate)

    return {
        "exposure_rate": exposure_rate,
        "exposed_customers": exposed_customers,
        "category_match_factor": category_match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "platform_subsidy_rate": project.platform_subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence_factor": project.category_influence_factor,
        "period_fluctuation_factors": factors,
        "period_volumes": period_volumes,
        "predicted_daily_orders": predicted,
        "customer_unit_price": customer_unit_price,
    }
