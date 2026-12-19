"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy), then the
category influence factor and the STL-based volume curves.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Mapping

from ..config import BASE_ORDER_CONVERSION, DEFAULT_LOCATION_FACTOR, LOCATION_FACTORS
from .time_series import build_volume_curves


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type keyword."""
    text = (business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_balance(categories: Mapping[str, float]) -> float:
    """Normalized Shannon entropy of category proportions (0 = single category, 1 = even)."""
    ratios = [ratio for ratio in categories.values() if ratio > 0]
    if len(ratios) <= 1:
        return 0.0
    total = sum(ratios)
    probabilities = [ratio / total for ratio in ratios]
    entropy = -sum(p * math.log(p) for p in probabilities)
    return entropy / math.log(len(ratios))


def category_match_factor(categories: Mapping[str, float]) -> float:
    """Category match multiplier applied to the base in-store conversion rate (0.8 - 1.2)."""
    return 0.8 + 0.4 * category_balance(categories)


def price_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand multiplier from a price cut funded by the platform subsidy.

    Constant-elasticity model: demand scales with (P_list / P_customer) ** elasticity.
    """
    net_price_ratio = 1.0 - subsidy_rate
    if net_price_ratio <= 0:
        raise ValueError("platform subsidy rate must be below 100%")
    return (1.0 / net_price_ratio) ** elasticity


def predict_daily_orders(project) -> dict:
    """Forecast average daily orders and volume fluctuation curves for a project."""
    location_factor = get_location_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    category_match = category_match_factor(project.categories)
    in_store_rate = min(1.0, project.conversion_rate * category_match)

    price_mult = price_multiplier(project.platform_subsidy_rate, project.price_elasticity)
    order_rate = min(1.0, BASE_ORDER_CONVERSION * price_mult)

    base_orders = exposure * in_store_rate * order_rate
    average_daily_orders = base_orders * project.category_influence_factor
    customer_unit_price = project.avg_item_price * (1.0 - project.platform_subsidy_rate)

    volume = build_volume_curves(average_daily_orders)
    return {
        "exposure": exposure,
        "location_factor": location_factor,
        "category_balance": category_balance(project.categories),
        "category_match": category_match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "price_multiplier": price_mult,
        "platform_subsidy_rate": project.platform_subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence_factor": project.category_influence_factor,
        "average_daily_orders": average_daily_orders,
        "customer_unit_price": customer_unit_price,
        "volume_curves": volume["curves"],
        "period_levels": volume["period_levels"],
        "seasonal_profile": volume["seasonal_profile"],
        "decomposition_method": volume["decomposition_method"],
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
