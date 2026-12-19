"""Three-tier order volume forecasting: exposure -> in-store conversion -> order conversion."""
from __future__ import annotations

import math
from typing import Any, Dict

from ..core.project_models import Project
from .time_series import build_volume_curves

BASE_ORDER_CONVERSION = 0.85
DEFAULT_LOCATION_FACTOR = 1.0
LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.15,
    "business": 1.10,
    "office": 1.10,
    "residential": 0.95,
    "school": 1.00,
    "transport hub": 1.25,
    "tourist": 1.20,
    "mixed": 1.05,
}


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    key = str(business_circle_type).strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def category_match_score(categories: Dict[str, float]) -> float:
    """Category match factor in [0.9, 1.1]: richer, balanced category mixes match better."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    if len(values) <= 1:
        return 0.9
    total = sum(values)
    probs = [v / total for v in values]
    entropy = -sum(p * math.log(p) for p in probs)
    normalized = entropy / math.log(len(values))
    return 0.9 + 0.2 * normalized


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Predict average daily orders and customer unit price.

    exposure = daily_customers x location factor
    in-store conversion = conversion_rate x category match
    order conversion = base order conversion x (1 + elasticity x subsidy rate)
    daily orders = exposure x in-store conversion x order conversion x category influence factor
    """
    subsidy = float(project.platform_subsidy_rate)
    elasticity = float(project.price_elasticity_coefficient)

    loc = location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * loc

    cat_match = category_match_score(project.categories)
    in_store_conversion = min(1.0, float(project.conversion_rate) * cat_match)

    # Price falls by the subsidy rate; demand rises by elasticity x price drop.
    demand_uplift = elasticity * subsidy
    order_conversion = min(1.0, BASE_ORDER_CONVERSION * (1.0 + demand_uplift))

    category_factor = float(project.category_influence_factor)
    daily_orders = exposure * in_store_conversion * order_conversion * category_factor

    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)

    return {
        "exposure": exposure,
        "location_factor": loc,
        "category_match": cat_match,
        "in_store_conversion_rate": in_store_conversion,
        "order_conversion_rate": order_conversion,
        "category_influence_factor": category_factor,
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "customer_unit_price": customer_unit_price,
        "predicted_daily_orders": daily_orders,
        "volume_curves": build_volume_curves(daily_orders),
    }
