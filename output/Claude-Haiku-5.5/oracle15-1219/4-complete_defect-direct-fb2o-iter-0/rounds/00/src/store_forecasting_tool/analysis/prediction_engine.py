"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy).
"""

from __future__ import annotations

from typing import Dict

from ..core.project_models import Project
from .config import get_settings
from .time_series import fluctuation_curves

# Exposure multipliers by business district type.
LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.0,
    "office": 1.1,
    "residential": 0.8,
    "tourist": 1.2,
    "university": 1.05,
    "transit hub": 1.15,
    "community": 0.75,
}
DEFAULT_LOCATION_FACTOR = 1.0

# Benchmark category mix (sorted descending) used for category match.
BENCHMARK_CATEGORY_MIX = (0.5, 0.3, 0.2)
DEFAULT_CATEGORY_MATCH = 0.8


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier for a business district type."""
    return LOCATION_FACTORS.get(business_circle_type.strip().lower(), DEFAULT_LOCATION_FACTOR)


def category_match(categories: Dict[str, float]) -> float:
    """Score in [0.5, 1.0] of how close the category mix is to the benchmark mix."""
    if not categories:
        return DEFAULT_CATEGORY_MATCH
    ratios = sorted((max(0.0, float(v)) for v in categories.values()), reverse=True)
    bench = sorted(BENCHMARK_CATEGORY_MIX, reverse=True)
    n = max(len(ratios), len(bench))
    ratios = ratios + [0.0] * (n - len(ratios))
    bench = list(bench) + [0.0] * (n - len(bench))
    l1 = sum(abs(a - b) for a, b in zip(ratios, bench))
    return max(0.5, 1.0 - l1 / 2.0)


def predict_daily_orders(project: Project) -> dict:
    """Predict daily orders and the effective customer unit price for a project."""
    settings = get_settings()

    # Tier 1: exposure based on location factors.
    loc = location_factor(project.business_circle_type)
    exposure = project.daily_customers * loc

    # Tier 2: in-store conversion based on category match.
    match = category_match(project.categories)
    in_store_rate = min(1.0, settings.base_in_store_rate * match)
    in_store_visitors = exposure * in_store_rate

    # Tier 3: order conversion based on price sensitivity to platform subsidy.
    effective_price = project.avg_item_price * (1.0 - settings.subsidy_rate)
    price_factor = 1.0 + settings.price_elasticity * settings.subsidy_rate
    order_conversion = min(1.0, project.conversion_rate * price_factor)

    base_orders = in_store_visitors * order_conversion * settings.category_influence
    curves = fluctuation_curves(base_orders)

    return {
        "exposure": exposure,
        "location_factor": loc,
        "category_match": match,
        "in_store_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "price_factor": price_factor,
        "order_conversion_rate": order_conversion,
        "effective_price": effective_price,
        "subsidy_rate": settings.subsidy_rate,
        "price_elasticity": settings.price_elasticity,
        "category_influence": settings.category_influence,
        "predicted_daily_orders": base_orders,
        "weekday_orders": curves["weekday_orders"],
        "weekend_orders": curves["weekend_orders"],
        "holiday_orders": curves["holiday_orders"],
        "weekly_order_curve": curves["weekly_order_curve"],
    }
