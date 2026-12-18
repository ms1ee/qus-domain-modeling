"""Order volume forecasting engine: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

from typing import Any, Dict, Tuple

from ..core.project_models import Project
from .time_series import build_period_curves

# Exposure multipliers by business district type (location factor).
LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "office": 1.15,
    "residential": 1.00,
    "university": 1.10,
    "tourist": 1.25,
    "transport_hub": 1.30,
    "mixed": 1.10,
}
DEFAULT_LOCATION_FACTOR = 1.0

# Appeal of each category for in-store conversion (category match).
CATEGORY_APPEAL: Dict[str, float] = {
    "staple": 1.00,
    "main": 1.05,
    "set_meal": 1.10,
    "snack": 0.95,
    "dessert": 1.00,
    "drink": 0.90,
}

# Share of in-store-intent customers who place an order at the reference price.
BASE_ORDER_CONVERSION = 0.85


def _key(text: str) -> str:
    return str(text).strip().lower().replace(" ", "_").replace("-", "_")


def compute_exposure(project: Project) -> Tuple[float, float]:
    """Tier 1: exposure predicted from location factors."""
    factor = LOCATION_FACTORS.get(_key(project.business_circle_type), DEFAULT_LOCATION_FACTOR)
    return project.daily_customers * factor, factor


def compute_category_match(project: Project) -> float:
    """Category match factor used by the in-store conversion tier."""
    total = sum(project.categories.values())
    if total <= 0:
        weighted = 1.0
    else:
        weighted = sum(
            ratio * CATEGORY_APPEAL.get(_key(name), 1.0)
            for name, ratio in project.categories.items()
        ) / total
    return weighted * project.category_influence


def compute_in_store_conversion(project: Project) -> Tuple[float, float]:
    """Tier 2: in-store conversion rate adjusted by category match."""
    match = compute_category_match(project)
    return min(1.0, project.conversion_rate * match), match


def compute_order_conversion(project: Project) -> float:
    """Tier 3: order conversion adjusted by price sensitivity to platform subsidies.

    Subsidy lowers the customer price by ``subsidy_rate``; with price elasticity
    ``e`` the order volume rises by ``e * subsidy_rate``.
    """
    uplift = 1.0 + project.price_elasticity * project.platform_subsidy_rate
    return min(1.0, BASE_ORDER_CONVERSION * uplift)


def customer_unit_price(project: Project) -> float:
    """Customer unit price after the platform subsidy."""
    return project.avg_item_price * (1.0 - project.platform_subsidy_rate)


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Predict average daily orders and period-specific order curves for a project."""
    exposure, location_factor = compute_exposure(project)
    in_store_rate, category_match = compute_in_store_conversion(project)
    in_store_visits = exposure * in_store_rate
    order_rate = compute_order_conversion(project)
    base_orders = in_store_visits * order_rate

    curves = build_period_curves(base_orders)

    return {
        "exposure": exposure,
        "location_factor": location_factor,
        "category_match": category_match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visits": in_store_visits,
        "order_conversion_rate": order_rate,
        "platform_subsidy_rate": project.platform_subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence": project.category_influence,
        "customer_unit_price": customer_unit_price(project),
        "predicted_daily_orders": base_orders,
        "weekly_profile": curves["weekly_profile"],
        "period_factors": curves["period_factors"],
        "period_daily_orders": curves["period_daily_orders"],
    }
