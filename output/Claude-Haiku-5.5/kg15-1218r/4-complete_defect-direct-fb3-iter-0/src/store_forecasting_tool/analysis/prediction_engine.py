"""Three-tier order volume forecasting engine.

exposure (location factors) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy),
multiplied by the category influence factor.
"""

from __future__ import annotations

from ..core.project_models import Project
from .seasonality import compute_fluctuation_curves

BASE_ORDER_CONVERSION = 0.60
CATEGORY_BENCHMARK = {"staple": 0.45, "side": 0.25, "beverage": 0.20, "dessert": 0.10}
BUSINESS_CIRCLE_FACTORS = {
    "transit": 1.25,
    "office": 1.20,
    "commercial": 1.15,
    "tourist": 1.10,
    "university": 1.10,
    "mixed": 1.05,
    "residential": 1.00,
    "industrial": 0.85,
}


def get_location_factor(project: Project) -> float:
    """Exposure multiplier from the business district type."""
    key = str(project.business_circle_type).strip().lower()
    return BUSINESS_CIRCLE_FACTORS.get(key, 1.0)


def get_category_match(categories: dict) -> float:
    """Category match score in [0.8, 1.2] based on distance to the benchmark mix."""
    keys = set(CATEGORY_BENCHMARK) | set(categories)
    distance = 0.5 * sum(
        abs(categories.get(key, 0.0) - CATEGORY_BENCHMARK.get(key, 0.0)) for key in keys
    )
    distance = min(1.0, max(0.0, distance))
    return 0.8 + 0.4 * (1.0 - distance)


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and the related forecasting details."""
    location_factor = get_location_factor(project)
    exposure = project.daily_customers * location_factor

    category_match = get_category_match(project.categories)
    in_store_conversion = min(1.0, max(0.0, project.conversion_rate * category_match))

    demand_uplift = 1.0 + project.price_elasticity * project.subsidy_rate
    order_conversion = min(1.0, BASE_ORDER_CONVERSION * demand_uplift)
    customer_unit_price = project.avg_item_price * (1.0 - project.subsidy_rate)

    daily_orders = (
        exposure
        * in_store_conversion
        * order_conversion
        * project.category_influence
    )
    curves = compute_fluctuation_curves(daily_orders)

    return {
        "predicted_daily_orders": daily_orders,
        "exposure": exposure,
        "location_factor": location_factor,
        "category_match": category_match,
        "in_store_conversion": in_store_conversion,
        "order_conversion": order_conversion,
        "demand_uplift": demand_uplift,
        "customer_unit_price": customer_unit_price,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence": project.category_influence,
        "fluctuation_curves": curves,
    }
