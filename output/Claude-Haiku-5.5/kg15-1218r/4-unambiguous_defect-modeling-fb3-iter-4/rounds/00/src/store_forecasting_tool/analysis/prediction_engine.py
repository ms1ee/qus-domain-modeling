"""Three-tier order volume forecasting: exposure -> in-store conversion -> order conversion."""
from __future__ import annotations

import math
from typing import Any, Dict, Mapping, Tuple

from ..analysis.time_series import build_volume_fluctuation

BASE_ORDER_CONVERSION = 0.85
CATEGORY_MATCH_FLOOR = 0.85

# (keywords matched against the lower-cased business district type, location factor, label)
LOCATION_FACTORS = (
    (("core", "cbd", "core commercial", "核心"), 1.25, "core commercial district"),
    (("transit", "station", "hub", "交通", "枢纽"), 1.20, "transit hub"),
    (("mall", "shopping", "商场", "购物"), 1.15, "shopping mall"),
    (("office", "写字楼", "办公"), 1.10, "office district"),
    (("school", "campus", "学校", "校园"), 1.00, "school / campus"),
    (("community", "residential", "社区", "住宅"), 0.95, "residential community"),
)
DEFAULT_LOCATION = (1.0, "general district")


def location_factor_for(business_circle_type: str) -> Tuple[float, str]:
    """Return the location exposure factor and a label for a business district type."""
    text = str(business_circle_type).strip().lower()
    for keywords, factor, label in LOCATION_FACTORS:
        if any(keyword in text for keyword in keywords):
            return factor, label
    return DEFAULT_LOCATION


def category_match_score(categories: Mapping[str, float]) -> float:
    """Score how well the category structure matches a balanced menu (0.85 - 1.0).

    Uses normalised Shannon entropy of the category proportions: a balanced
    three-level menu scores close to 1.0, a single-category menu scores the floor.
    """
    values = [float(v) for v in categories.values() if float(v) > 0]
    count = len(values)
    if count <= 1:
        return CATEGORY_MATCH_FLOOR
    total = sum(values)
    probabilities = [v / total for v in values]
    entropy = -sum(p * math.log(p) for p in probabilities)
    normalized = entropy / math.log(count)
    return CATEGORY_MATCH_FLOOR + (1.0 - CATEGORY_MATCH_FLOOR) * normalized


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def predict_daily_orders(project) -> Dict[str, Any]:
    """Forecast average daily orders and the weekly/holiday fluctuation profile.

    Chain:
      1. Exposure = daily customers x location factor
      2. In-store conversion = conversion rate x category match
      3. Order conversion = base order conversion x demand multiplier from the platform
         subsidy under a price elasticity model (1 + subsidy x elasticity)
      4. Daily orders = exposure x in-store conversion x order conversion x category influence
    """
    location_factor, location_label = location_factor_for(project.business_circle_type)
    exposure = float(project.daily_customers) * location_factor

    category_match = category_match_score(project.categories)
    in_store_rate = _clamp(float(project.conversion_rate) * category_match, 0.0, 1.0)

    subsidy = float(project.platform_subsidy_rate)
    elasticity = float(project.price_elasticity)
    demand_multiplier = 1.0 + subsidy * elasticity
    order_rate = min(1.0, BASE_ORDER_CONVERSION * demand_multiplier)

    in_store_customers = exposure * in_store_rate
    influence = float(project.category_influence_factor)
    base_orders = in_store_customers * order_rate * influence

    fluctuation = build_volume_fluctuation(base_orders, float(project.holiday_multiplier))

    return {
        "location_type": location_label,
        "location_factor": location_factor,
        "exposure": round(exposure, 2),
        "category_match": round(category_match, 4),
        "in_store_conversion": round(in_store_rate, 4),
        "in_store_customers": round(in_store_customers, 2),
        "order_conversion": round(order_rate, 4),
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "demand_multiplier": round(demand_multiplier, 4),
        "category_influence_factor": influence,
        "predicted_daily_orders": base_orders,
        "weekday_orders": fluctuation["weekday_orders"],
        "weekend_orders": fluctuation["weekend_orders"],
        "holiday_orders": fluctuation["holiday_orders"],
        "weekday_multiplier": fluctuation["weekday_multiplier"],
        "weekend_multiplier": fluctuation["weekend_multiplier"],
        "holiday_multiplier": fluctuation["holiday_multiplier"],
        "weekly_curve": fluctuation["weekly_curve"],
        "decomposition_method": fluctuation["decomposition_method"],
    }
