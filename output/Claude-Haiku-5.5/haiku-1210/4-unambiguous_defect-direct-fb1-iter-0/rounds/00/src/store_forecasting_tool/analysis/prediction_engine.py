"""Three-tier order volume forecasting engine.

Conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity with platform subsidy)
    -> daily orders (category influence factor applied).
"""

from __future__ import annotations

from typing import Any

from ..core.project_models import Project
from .time_series import build_fluctuation_profile

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_FACTOR = 1.0
BASE_INSTORE_CONVERSION = 0.30

LOCATION_FACTORS: dict[str, float] = {
    "core commercial": 1.20,
    "transport hub": 1.25,
    "commercial": 1.15,
    "entertainment": 1.15,
    "office": 1.10,
    "tourist": 1.10,
    "residential": 1.00,
    "community": 1.00,
    "campus": 0.95,
}


def get_location_factor(business_circle_type: str) -> float:
    """Return the exposure multiplier for a business district type."""
    text = (business_circle_type or "").strip().lower()
    if text in LOCATION_FACTORS:
        return LOCATION_FACTORS[text]
    for key, value in LOCATION_FACTORS.items():
        if key in text:
            return value
    return 1.0


def compute_category_match(categories: dict[str, float]) -> float:
    """Return the in-store conversion multiplier based on category diversity.

    Diversity is 1 - HHI of category shares. The result lies in [0.85, 1.15].
    """
    values = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(values)
    if total <= 0:
        return 0.9
    hhi = sum((v / total) ** 2 for v in values)
    diversity = 1.0 - hhi
    return 0.85 + 0.3 * diversity


def compute_price_multiplier(subsidy_rate: float, price_elasticity: float) -> float:
    """Demand multiplier from a platform subsidy lowering the customer price.

    Follows a constant elasticity model: Q2/Q1 = (P2/P1) ** (-e),
    where P2/P1 = 1 - subsidy_rate.
    """
    return (1.0 - subsidy_rate) ** (-price_elasticity)


def predict_with_parameters(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_factor: float = DEFAULT_CATEGORY_FACTOR,
) -> dict[str, Any]:
    """Forecast daily orders with explicit model parameters."""
    if not (0.0 <= subsidy_rate < 1.0):
        raise ValueError("Platform subsidy rate must be within [0, 1).")
    if price_elasticity < 0:
        raise ValueError("Price elasticity coefficient must be non-negative.")
    if category_factor < 0:
        raise ValueError("Category influence factor must be non-negative.")

    location = get_location_factor(project.business_circle_type)
    exposure = max(float(project.daily_customers), 0.0) * location

    category_match = compute_category_match(project.categories)
    instore_rate = BASE_INSTORE_CONVERSION * category_match
    entrants = exposure * instore_rate

    price_multiplier = compute_price_multiplier(subsidy_rate, price_elasticity)
    order_conversion = min(1.0, max(float(project.conversion_rate), 0.0) * price_multiplier)

    daily_orders = entrants * order_conversion * category_factor
    customer_price = float(project.avg_item_price) * (1.0 - subsidy_rate)

    profile = build_fluctuation_profile(daily_orders)

    return {
        "exposure": round(exposure, 2),
        "location_factor": location,
        "category_match": round(category_match, 4),
        "instore_conversion_rate": round(instore_rate, 4),
        "entrants_per_day": round(entrants, 2),
        "subsidy_rate": subsidy_rate,
        "price_elasticity": price_elasticity,
        "price_multiplier": round(price_multiplier, 4),
        "order_conversion_rate": round(order_conversion, 4),
        "category_influence_factor": category_factor,
        "predicted_daily_orders": round(daily_orders, 2),
        "list_price": float(project.avg_item_price),
        "avg_item_price": customer_price,
        "period_factors": profile["period_factors"],
        "period_order_volumes": profile["period_orders"],
        "weekly_curve": profile["weekly_curve"],
    }


def predict_daily_orders(project: Project) -> dict:
    """Forecast daily orders using the default model parameters."""
    return predict_with_parameters(
        project,
        subsidy_rate=DEFAULT_SUBSIDY_RATE,
        price_elasticity=DEFAULT_PRICE_ELASTICITY,
        category_factor=DEFAULT_CATEGORY_FACTOR,
    )
