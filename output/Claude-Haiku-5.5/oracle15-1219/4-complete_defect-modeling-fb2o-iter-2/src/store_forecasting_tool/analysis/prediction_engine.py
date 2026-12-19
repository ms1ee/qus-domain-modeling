"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor)  ->  in-store conversion (category match)
    ->  order conversion (price sensitivity to platform subsidies)
"""

from __future__ import annotations

from typing import Any

from ..core.project_models import Project
from .time_series import build_demand_curves

BASE_IN_STORE_CONVERSION = 0.6
DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
DEFAULT_LOCATION_FACTOR = 1.0

# Keyword (lower case) -> exposure multiplier for the business district type.
LOCATION_FACTORS: tuple[tuple[str, float], ...] = (
    ("cbd", 1.20),
    ("office", 1.15),
    ("mall", 1.15),
    ("school", 1.10),
    ("tourist", 1.10),
    ("residential", 0.95),
    ("community", 0.95),
    ("street", 1.00),
)


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = (business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_FACTORS:
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def normalize_categories(categories: dict[str, float]) -> dict[str, float]:
    """Keep positive proportions and normalise them to sum to 1."""
    cleaned = {str(key): float(value) for key, value in (categories or {}).items() if float(value) > 0}
    total = sum(cleaned.values())
    if total <= 0:
        return {}
    return {key: value / total for key, value in cleaned.items()}


def category_match_factor(categories: dict[str, float]) -> float:
    """Category match multiplier in [0.9, 1.1] based on category diversity.

    A balanced, diversified menu attracts more customers to enter the store.
    """
    shares = list(normalize_categories(categories).values())
    count = len(shares)
    if count <= 1:
        return 0.9
    concentration = sum(share * share for share in shares)
    diversity = (1.0 - concentration) / (1.0 - 1.0 / count)
    return 0.9 + 0.2 * diversity


def predict_daily_orders(project: Project) -> dict[str, Any]:
    """Forecast daily orders using the default model parameters."""
    return build_forecast(project)


def build_forecast(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> dict[str, Any]:
    """Run the three-tier forecast with adjustable parameters.

    Platform subsidies reduce the customer unit price by ``subsidy_rate``.
    Demand responds through the price elasticity coefficient:
    demand change = elasticity * subsidy_rate.
    """
    subsidy_rate = float(subsidy_rate)
    price_elasticity = float(price_elasticity)
    category_influence = float(category_influence)
    if not 0.0 <= subsidy_rate < 1.0:
        raise ValueError("subsidy_rate must be within [0, 1)")
    if price_elasticity < 0:
        raise ValueError("price_elasticity must be non-negative")
    if category_influence <= 0:
        raise ValueError("category_influence must be positive")

    location = location_factor(project.business_circle_type)
    exposure = max(0.0, project.daily_customers) * location

    match = category_match_factor(project.categories)
    in_store = min(1.0, BASE_IN_STORE_CONVERSION * match * category_influence)

    demand_uplift = price_elasticity * subsidy_rate
    order_conversion = min(1.0, max(0.0, project.conversion_rate) * (1.0 + demand_uplift))

    customer_unit_price = project.avg_item_price * (1.0 - subsidy_rate)
    predicted_orders = exposure * in_store * order_conversion

    stages = [
        {
            "stage_name": "exposure",
            "stage_order": 1,
            "conversion_rate": float(location),
            "basis": "location factor of business district type",
        },
        {
            "stage_name": "in_store",
            "stage_order": 2,
            "conversion_rate": float(in_store),
            "basis": "category match factor and category influence",
        },
        {
            "stage_name": "order",
            "stage_order": 3,
            "conversion_rate": float(order_conversion),
            "basis": "price sensitivity to platform subsidy (elasticity)",
        },
    ]

    return {
        "predicted_daily_orders": float(predicted_orders),
        "exposure": float(exposure),
        "location_factor": float(location),
        "category_match_factor": float(match),
        "category_influence": float(category_influence),
        "in_store_conversion": float(in_store),
        "order_conversion": float(order_conversion),
        "subsidy_rate": float(subsidy_rate),
        "price_elasticity": float(price_elasticity),
        "demand_uplift": float(demand_uplift),
        "customer_unit_price": float(customer_unit_price),
        "conversion_stages": stages,
        "demand_curves": build_demand_curves(predicted_orders),
    }
