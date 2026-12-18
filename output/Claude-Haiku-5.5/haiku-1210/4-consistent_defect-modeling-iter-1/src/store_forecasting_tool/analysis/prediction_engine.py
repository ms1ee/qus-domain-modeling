"""Order volume forecasting: exposure -> in-store conversion -> order conversion.

daily orders = exposed customers
               x in-store conversion rate (scaled by category match)
               x order conversion rate (scaled by price elasticity under platform subsidy)
               x category influence factor
"""

from __future__ import annotations

import math
from typing import Any, Dict, Mapping

from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
)
from .time_series import build_weekly_order_curves

BASE_EXPOSURE_RATE = 0.25
BASE_ORDER_CONVERSION_RATE = 0.60
CATEGORY_MATCH_FLOOR = 0.85
CATEGORY_MATCH_SPAN = 0.30
DEFAULT_LOCATION_FACTOR = 1.0

LOCATION_FACTORS = (
    ("cbd", 1.20),
    ("business", 1.20),
    ("office", 1.15),
    ("commercial", 1.10),
    ("transport", 1.20),
    ("station", 1.20),
    ("university", 1.10),
    ("campus", 1.10),
    ("tourist", 1.10),
    ("residential", 0.85),
    ("community", 0.90),
    ("suburb", 0.80),
    ("写字楼", 1.15),
    ("商业", 1.10),
    ("交通", 1.20),
    ("高校", 1.10),
    ("景区", 1.10),
    ("住宅", 0.85),
    ("社区", 0.90),
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_exposure_factor(business_circle_type: str) -> float:
    """Location factor from the business district type (exposure driver)."""
    text = str(business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_FACTORS:
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match_factor(categories: Mapping[str, float]) -> float:
    """Category match factor: a balanced category structure converts better.

    Uses the normalised Shannon entropy of the category proportions (0 = single category,
    1 = perfectly balanced), mapped into the range [0.85, 1.15].
    """
    values = [max(float(v), 0.0) for v in categories.values()]
    total = sum(values)
    if len(values) <= 1 or total <= 0:
        return CATEGORY_MATCH_FLOOR
    probabilities = [v / total for v in values if v > 0]
    entropy = -sum(p * math.log(p) for p in probabilities)
    max_entropy = math.log(len(values))
    balance = entropy / max_entropy if max_entropy > 0 else 0.0
    return CATEGORY_MATCH_FLOOR + CATEGORY_MATCH_SPAN * balance


def predict_daily_orders(project: Any) -> Dict[str, Any]:
    """Forecast average daily orders and the weekday/weekend/holiday volume curves."""
    location_factor = location_exposure_factor(project.business_circle_type)
    exposure_rate = _clamp(BASE_EXPOSURE_RATE * location_factor, 0.01, 0.95)
    exposed_customers = max(float(project.daily_customers), 0.0) * exposure_rate

    match = category_match_factor(project.categories)
    in_store_rate = _clamp(float(project.conversion_rate) * match, 0.0, 1.0)

    subsidy = float(getattr(project, "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE))
    elasticity = float(getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY))
    volume_uplift = 1.0 + elasticity * subsidy
    order_rate = _clamp(BASE_ORDER_CONVERSION_RATE * volume_uplift, 0.0, 1.0)

    category_factor = float(getattr(project, "category_influence_factor",
                                    DEFAULT_CATEGORY_INFLUENCE_FACTOR))

    daily_orders = max(exposed_customers * in_store_rate * order_rate * category_factor, 0.0)
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)

    curves = build_weekly_order_curves(daily_orders)

    return {
        "location_factor": float(location_factor),
        "exposure_rate": float(exposure_rate),
        "exposed_customers": float(exposed_customers),
        "category_match_factor": float(match),
        "in_store_conversion_rate": float(in_store_rate),
        "order_conversion_rate": float(order_rate),
        "platform_subsidy_rate": float(subsidy),
        "price_elasticity": float(elasticity),
        "volume_uplift_from_subsidy": float(volume_uplift),
        "category_influence_factor": float(category_factor),
        "customer_unit_price": float(customer_unit_price),
        "predicted_daily_orders": float(daily_orders),
        "weekly_profile": [float(v) for v in curves["weekly_profile"]],
        "order_volume_curves": {k: float(v) for k, v in curves["order_volume_curves"].items()},
        "decomposition_method": str(curves["decomposition_method"]),
    }
