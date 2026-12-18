"""Three-stage order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match and
category influence) -> order conversion (platform subsidy and price elasticity).
"""

from __future__ import annotations

from typing import Dict

from ..core.project_models import DEFAULT_CATEGORY_INFLUENCE, Project
from .time_series import build_order_volume_curves

BASE_ORDER_CONVERSION = 0.60
MAX_CATEGORY_MATCH_BONUS = 0.20
DEFAULT_LOCATION_FACTOR = 1.0

LOCATION_FACTORS: Dict[str, float] = {
    "office_district": 1.10,
    "residential": 1.00,
    "campus": 1.05,
    "shopping_mall": 1.15,
    "transport_hub": 1.20,
    "tourist": 0.95,
    "mixed": 1.05,
}


def normalise_circle_type(value: str) -> str:
    """Normalise a business district type label to a lookup key."""
    return "_".join(str(value or "").strip().lower().split())


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier for the business district type."""
    return LOCATION_FACTORS.get(normalise_circle_type(business_circle_type), DEFAULT_LOCATION_FACTOR)


def calculate_exposure(project: Project) -> float:
    """Stage 1: location-adjusted exposure."""
    return max(project.daily_customers, 0.0) * get_location_factor(project.business_circle_type)


def calculate_category_match(categories: Dict[str, float]) -> float:
    """Category match score in [1.0, 1.2]; a more diversified mix matches better."""
    positive = [v for v in categories.values() if v > 0]
    total = sum(positive)
    if total <= 0:
        return 1.0
    hhi = sum((v / total) ** 2 for v in positive)
    return 1.0 + MAX_CATEGORY_MATCH_BONUS * (1.0 - hhi)


def calculate_category_influence(project: Project) -> float:
    """Share-weighted category influence factor (1.0 when no factors are set)."""
    positive = {k: v for k, v in project.categories.items() if v > 0}
    total = sum(positive.values())
    if total <= 0:
        return DEFAULT_CATEGORY_INFLUENCE
    return sum(
        (value / total) * project.category_influence_factors.get(name, DEFAULT_CATEGORY_INFLUENCE)
        for name, value in positive.items()
    )


def calculate_subsidized_price(project: Project) -> float:
    """Customer unit price after the platform subsidy."""
    return project.avg_item_price * (1.0 - project.platform_subsidy_rate)


def calculate_demand_multiplier(project: Project) -> float:
    """Price elasticity model: a subsidy-driven price drop lifts demand by elasticity x rate."""
    return 1.0 + project.price_elasticity * project.platform_subsidy_rate


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders with the three-tier conversion chain."""
    location_factor = get_location_factor(project.business_circle_type)
    exposure = calculate_exposure(project)
    category_match = calculate_category_match(project.categories)
    category_influence = calculate_category_influence(project)
    in_store_rate = min(1.0, project.conversion_rate * category_match * category_influence)
    in_store_visitors = exposure * in_store_rate

    subsidized_price = calculate_subsidized_price(project)
    demand_multiplier = calculate_demand_multiplier(project)
    order_rate = min(1.0, BASE_ORDER_CONVERSION * demand_multiplier)

    predicted = in_store_visitors * order_rate
    curves = build_order_volume_curves(predicted)

    return {
        "location_factor": location_factor,
        "exposure": exposure,
        "category_match": category_match,
        "category_influence": category_influence,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "platform_subsidy_rate": project.platform_subsidy_rate,
        "subsidy_adjusted_price": subsidized_price,
        "price_demand_multiplier": demand_multiplier,
        "order_conversion_rate": order_rate,
        "predicted_daily_orders": predicted,
        "order_volume_curves": curves,
    }
