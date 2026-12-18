"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""
from __future__ import annotations

from typing import Dict

from ..core.constants import (
    BASE_ORDER_CONVERSION,
    BENCHMARK_PRICE,
    BUSINESS_CIRCLE_EXPOSURE,
    CATEGORY_MATCH,
    PRICE_INDEX_RANGE,
    PRICE_SENSITIVITY_SLOPE,
    TIER1_CITIES,
    TIER1_CITY_EXPOSURE,
)
from ..core.project_models import Project
from .time_series import build_weekly_fluctuation


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def calculate_exposure(project: Project) -> float:
    """Step 1: exposure predicted from location factors (traffic x district x city tier)."""
    circle = str(project.business_circle_type).strip().lower()
    district_factor = BUSINESS_CIRCLE_EXPOSURE.get(circle, 1.0)
    city_factor = TIER1_CITY_EXPOSURE if str(project.city).strip().lower() in TIER1_CITIES else 1.0
    return max(0.0, float(project.daily_customers)) * district_factor * city_factor


def calculate_category_match(categories: Dict[str, float]) -> float:
    """Ratio-weighted category match score (about 1.0 for a neutral mix)."""
    total = sum(max(0.0, float(r)) for r in categories.values())
    if total <= 0:
        return 1.0
    score = sum(
        max(0.0, float(ratio)) * CATEGORY_MATCH.get(str(name).strip().lower(), 1.0)
        for name, ratio in categories.items()
    )
    return score / total


def calculate_price_index(effective_price: float, elasticity: float) -> float:
    """Price sensitivity index: lower customer prices raise order conversion."""
    deviation = (effective_price - BENCHMARK_PRICE) / BENCHMARK_PRICE
    return _clamp(1.0 - elasticity * PRICE_SENSITIVITY_SLOPE * deviation, *PRICE_INDEX_RANGE)


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and the weekly fluctuation curves."""
    exposure = calculate_exposure(project)

    # Step 2: in-store conversion adjusted by category match.
    category_match = calculate_category_match(project.categories)
    in_store_conversion = _clamp(float(project.conversion_rate) * category_match, 0.0, 1.0)

    # Step 3: order conversion adjusted by price sensitivity under platform subsidy.
    subsidy_rate = _clamp(float(project.subsidy_rate), 0.0, 1.0)
    elasticity = max(0.0, float(project.price_elasticity))
    effective_price = float(project.avg_item_price) * (1.0 - subsidy_rate)
    price_index = calculate_price_index(effective_price, elasticity)
    order_conversion = _clamp(BASE_ORDER_CONVERSION * price_index, 0.0, 1.0)

    # Subsidy demand uplift via price elasticity: %dQ = elasticity * %dP.
    subsidy_demand_multiplier = 1.0 + elasticity * subsidy_rate
    category_influence = max(0.0, float(project.category_influence))

    predicted = (exposure * in_store_conversion * order_conversion
                 * subsidy_demand_multiplier * category_influence)
    fluctuation = build_weekly_fluctuation(predicted)

    return {
        "exposure": round(exposure, 4),
        "category_match": round(category_match, 4),
        "in_store_conversion": round(in_store_conversion, 4),
        "price_index": round(price_index, 4),
        "order_conversion": round(order_conversion, 4),
        "effective_item_price": round(effective_price, 4),
        "subsidy_rate": subsidy_rate,
        "subsidy_demand_multiplier": round(subsidy_demand_multiplier, 4),
        "category_influence": category_influence,
        "predicted_daily_orders": round(predicted, 4),
        "weekly_factors": fluctuation["weekly_factors"],
        "fluctuation_curve": fluctuation["fluctuation_curve"],
        "period_volumes": fluctuation["period_volumes"],
    }
