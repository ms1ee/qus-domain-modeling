"""Order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy).
Weekday / weekend / holiday fluctuation is derived from an STL-style decomposition
of a reference weekly demand pattern.
"""
from __future__ import annotations

import random
from functools import lru_cache
from typing import Any, Dict, Tuple

from ..core.project_models import Project
from .time_series import decompose_series

LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "business": 1.15,
    "tourist": 1.15,
    "transport": 1.10,
    "office": 1.10,
    "mixed": 1.05,
    "community": 1.00,
    "residential": 1.00,
    "campus": 0.95,
    "industrial": 0.85,
}
DEFAULT_LOCATION_FACTOR = 1.0
BASE_ORDER_CONVERSION = 0.85  # industry benchmark for order conversion before price effects
CATEGORY_MATCH_BASE = 0.90
CATEGORY_MATCH_SPAN = 0.20
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DOW_PATTERN = [0.92, 0.90, 0.92, 0.95, 1.08, 1.25, 1.30]
HOLIDAY_INDICES = (21, 22, 23)
HOLIDAY_BOOST = 1.35
REFERENCE_DAYS = 56
REFERENCE_SEED = 20240101


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier from the business district type."""
    text = (business_circle_type or "").lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def compute_category_match(project: Project) -> float:
    """Category match factor in [0.9, 1.1] based on menu diversity (1 - HHI, normalized)."""
    shares = list(project.category_shares().values())
    n = len(shares)
    if n <= 1:
        diversity = 0.0
    else:
        hhi = sum(s * s for s in shares)
        diversity = (1.0 - hhi) / (1.0 - 1.0 / n)
        diversity = min(max(diversity, 0.0), 1.0)
    return CATEGORY_MATCH_BASE + CATEGORY_MATCH_SPAN * diversity


def compute_order_conversion(project: Project) -> Tuple[float, float]:
    """Order conversion after price sensitivity. Returns (order_conversion, demand_uplift).

    A platform subsidy lowers the customer unit price by ``subsidy_rate``; with price
    elasticity e, demand rises by e * subsidy_rate.
    """
    uplift = 1.0 + project.price_elasticity * project.subsidy_rate
    conversion = min(1.0, BASE_ORDER_CONVERSION * uplift)
    return conversion, uplift


@lru_cache(maxsize=1)
def _reference_factors() -> Tuple[Tuple[float, ...], float, float, float]:
    """Derive day-type factors from a reference weekly pattern via STL-style decomposition."""
    rng = random.Random(REFERENCE_SEED)
    values = []
    for i in range(REFERENCE_DAYS):
        boost = HOLIDAY_BOOST if i in HOLIDAY_INDICES else 1.0
        noise = 1.0 + rng.gauss(0.0, 0.02)
        values.append(100.0 * DOW_PATTERN[i % 7] * boost * noise)

    decomposition = decompose_series(values, period=7)
    seasonal_index = decomposition["seasonal_index"]
    seasonal = decomposition["seasonal"]

    weekday_factor = sum(seasonal_index[:5]) / 5.0
    weekend_factor = sum(seasonal_index[5:]) / 2.0

    level = sum(v / s for v, s in zip(values, seasonal)) / len(values)
    holiday_level = sum(values[i] / seasonal_index[i % 7] for i in HOLIDAY_INDICES) / len(HOLIDAY_INDICES)
    holiday_factor = holiday_level / level

    return tuple(seasonal_index), weekday_factor, weekend_factor, holiday_factor


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Predict average daily orders and the time-period fluctuation for a project."""
    location_factor = get_location_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    category_match = compute_category_match(project)
    in_store_conversion = min(
        1.0, project.conversion_rate * category_match * project.category_influence_factor
    )

    order_conversion, demand_uplift = compute_order_conversion(project)
    original_price = project.avg_item_price
    customer_unit_price = original_price * (1.0 - project.subsidy_rate)

    daily_orders = exposure * in_store_conversion * order_conversion

    seasonal_index, weekday_factor, weekend_factor, holiday_factor = _reference_factors()
    weekly_curve = {DAY_NAMES[i]: daily_orders * seasonal_index[i] for i in range(7)}

    return {
        "predicted_daily_orders": daily_orders,
        "exposure": exposure,
        "location_factor": location_factor,
        "category_match": category_match,
        "category_influence_factor": project.category_influence_factor,
        "in_store_conversion": in_store_conversion,
        "base_order_conversion": BASE_ORDER_CONVERSION,
        "order_conversion": order_conversion,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "demand_uplift": demand_uplift,
        "original_item_price": original_price,
        "customer_unit_price": customer_unit_price,
        "weekday_orders": daily_orders * weekday_factor,
        "weekend_orders": daily_orders * weekend_factor,
        "holiday_orders": daily_orders * holiday_factor,
        "day_type_factors": {
            "weekday": weekday_factor,
            "weekend": weekend_factor,
            "holiday": holiday_factor,
        },
        "weekly_fluctuation_curve": weekly_curve,
        "seasonal_index": {DAY_NAMES[i]: seasonal_index[i] for i in range(7)},
    }
