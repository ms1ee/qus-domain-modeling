"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

import math

from .time_series import DECOMPOSITION_METHOD, build_fluctuation_curves

EXPOSURE_BY_CIRCLE: tuple[tuple[tuple[str, ...], float], ...] = (
    (("transport", "station", "subway", "hub"), 0.95),
    (("mall", "commercial", "shopping", "downtown", "pedestrian"), 0.90),
    (("office", "business"), 0.85),
    (("campus", "university", "school"), 0.80),
    (("tourist", "scenic"), 0.75),
    (("residential", "community"), 0.70),
)
DEFAULT_EXPOSURE = 0.70
REFERENCE_TRAFFIC = 2000.0
MAX_EXPOSURE = 0.98
MAX_IN_STORE_CONVERSION = 0.95
ORDER_CONVERSION_BASE = 0.90
MAX_ORDER_CONVERSION = 0.98


def subsidized_unit_price(project) -> float:
    """Customer unit price after the platform subsidy is applied."""
    return project.avg_item_price * (1.0 - project.subsidy_rate)


def exposure_rate_for(business_circle_type: str, daily_customers: float) -> float:
    """Exposure prediction based on the location (business circle type and traffic density)."""
    text = (business_circle_type or "").lower()
    base = DEFAULT_EXPOSURE
    for keywords, value in EXPOSURE_BY_CIRCLE:
        if any(keyword in text for keyword in keywords):
            base = value
            break
    density = min(1.0, max(0.0, daily_customers / REFERENCE_TRAFFIC))
    return min(MAX_EXPOSURE, base * (0.9 + 0.1 * density))


def category_diversity(categories: dict[str, float]) -> float:
    """Normalized Shannon entropy of the category proportions, in [0, 1]."""
    props = [p for p in categories.values() if p > 0]
    if len(props) <= 1:
        return 0.0
    total = sum(props)
    entropy = -sum((p / total) * math.log(p / total) for p in props)
    return entropy / math.log(len(props))


def in_store_conversion_rate(project) -> float:
    """In-store conversion based on how well the category mix matches demand."""
    match_factor = project.category_influence_factor * (0.9 + 0.2 * category_diversity(project.categories))
    return min(MAX_IN_STORE_CONVERSION, max(0.0, project.conversion_rate * match_factor))


def order_conversion_rate(project) -> float:
    """Order conversion adjusted for price sensitivity under the subsidy."""
    uplift = project.price_elasticity * project.subsidy_rate
    return min(MAX_ORDER_CONVERSION, ORDER_CONVERSION_BASE * (1.0 + uplift))


def predict_daily_orders(project) -> dict:
    """Two-tier order prediction with weekday/weekend/holiday fluctuation curves."""
    exposure = exposure_rate_for(project.business_circle_type, project.daily_customers)
    in_store = in_store_conversion_rate(project)
    order_conv = order_conversion_rate(project)

    exposed_customers = project.daily_customers * exposure
    in_store_visitors = exposed_customers * in_store
    average_daily_orders = in_store_visitors * order_conv

    curves = build_fluctuation_curves(average_daily_orders)
    return {
        "exposure_rate": exposure,
        "in_store_conversion_rate": in_store,
        "order_conversion_rate": order_conv,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence_factor": project.category_influence_factor,
        "category_diversity": category_diversity(project.categories),
        "subsidized_unit_price": subsidized_unit_price(project),
        "average_daily_orders": average_daily_orders,
        "fluctuation_curves": curves,
        "decomposition_method": DECOMPOSITION_METHOD,
    }
