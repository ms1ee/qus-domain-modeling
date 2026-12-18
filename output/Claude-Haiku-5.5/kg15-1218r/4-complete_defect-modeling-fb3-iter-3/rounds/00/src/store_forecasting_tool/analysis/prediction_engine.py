"""Order volume forecasting: exposure -> in-store conversion -> order conversion,
with platform subsidy price elasticity and STL-based volume curves."""

from __future__ import annotations

import math
import random
from typing import Any, Dict, List

from ..core.project_models import Project
from .stl import decompose_stl

EXPOSURE_RATE_BY_CIRCLE: Dict[str, float] = {
    "commercial": 0.45,
    "business": 0.42,
    "office": 0.40,
    "university": 0.40,
    "school": 0.38,
    "residential": 0.35,
    "hospital": 0.36,
    "transit": 0.44,
    "tourist": 0.50,
    "mixed": 0.42,
}
DEFAULT_EXPOSURE_RATE = 0.35
BASE_ORDER_CONVERSION_RATE = 0.45
CATEGORY_MATCH_MIN = 0.80
CATEGORY_MATCH_RANGE = 0.40

HISTORY_DAYS = 56                 # eight weeks of synthetic daily history
SEASONAL_PERIOD = 7               # weekly seasonality
HOLIDAY_CYCLE_DAYS = 28           # a holiday block every four weeks
HOLIDAY_DAYS_PER_CYCLE = 3
DAY_TYPE_MULTIPLIER: Dict[str, float] = {"weekday": 1.0, "weekend": 1.25, "holiday": 1.45}
PERIOD_TYPES = ("weekday", "weekend", "holiday")
RANDOM_SEED = 20240101
NOISE_SIGMA = 0.03


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def resolve_exposure_rate(business_circle_type: str) -> float:
    """Location-based exposure rate for the business district type."""
    key = (business_circle_type or "").strip().lower()
    if key in EXPOSURE_RATE_BY_CIRCLE:
        return EXPOSURE_RATE_BY_CIRCLE[key]
    for known, rate in EXPOSURE_RATE_BY_CIRCLE.items():
        if known in key:
            return rate
    return DEFAULT_EXPOSURE_RATE


def category_match_score(categories: Dict[str, float]) -> float:
    """Category match multiplier in [0.8, 1.2] based on normalised category diversity."""
    proportions = [p for p in categories.values() if p > 0]
    total = sum(proportions)
    if total <= 0 or len(proportions) <= 1:
        return CATEGORY_MATCH_MIN
    probabilities = [p / total for p in proportions]
    entropy = -sum(p * math.log(p) for p in probabilities)
    diversity = entropy / math.log(len(probabilities))
    return CATEGORY_MATCH_MIN + CATEGORY_MATCH_RANGE * diversity


def _day_type(index: int) -> str:
    """Day 0 is a Monday; the first holiday days of each holiday cycle are holidays."""
    if index % HOLIDAY_CYCLE_DAYS < HOLIDAY_DAYS_PER_CYCLE:
        return "holiday"
    return "weekend" if index % 7 >= 5 else "weekday"


def build_volume_curves(base_daily_orders: float) -> Dict[str, Dict[str, Any]]:
    """Generate STL-decomposed order volume curves for weekdays, weekends and holidays."""
    rng = random.Random(RANDOM_SEED)
    day_types = [_day_type(i) for i in range(HISTORY_DAYS)]
    history: List[float] = []
    for day_type in day_types:
        noise = rng.gauss(0.0, NOISE_SIGMA)
        history.append(max(0.0, base_daily_orders * DAY_TYPE_MULTIPLIER[day_type] * (1.0 + noise)))

    decomposition = decompose_stl(history, SEASONAL_PERIOD)
    curves: Dict[str, Dict[str, Any]] = {}
    for period_type in PERIOD_TYPES:
        indices = [i for i, t in enumerate(day_types) if t == period_type]
        if not indices:
            continue
        observed = [history[i] for i in indices]
        curves[period_type] = {
            "periodType": period_type,
            "dayCount": len(indices),
            "trendComponent": [round(decomposition["trend"][i], 4) for i in indices],
            "seasonalComponent": [round(decomposition["seasonal"][i], 4) for i in indices],
            "residualComponent": [round(decomposition["residual"][i], 4) for i in indices],
            "observedDailyOrders": [round(v, 4) for v in observed],
            "meanDailyOrders": round(sum(observed) / len(observed), 4),
        }
    return curves


def predict_daily_orders(project: Project) -> dict:
    """Run the three-tier conversion model and volume curve generation for a project."""
    exposure_rate = resolve_exposure_rate(project.business_circle_type)
    match_score = category_match_score(project.categories)
    in_store_rate = clamp(
        project.conversion_rate * match_score * project.category_influence_factor, 0.0, 1.0
    )
    subsidy = project.subsidy_rate
    demand_lift = project.price_elasticity * subsidy
    order_rate = clamp(BASE_ORDER_CONVERSION_RATE * (1.0 + demand_lift), 0.0, 1.0)

    exposed_customers = project.daily_customers * exposure_rate
    in_store_visitors = exposed_customers * in_store_rate
    predicted_orders = in_store_visitors * order_rate
    customer_unit_price = project.avg_item_price * (1.0 - subsidy)

    curves = build_volume_curves(predicted_orders)
    return {
        "exposure_rate": round(exposure_rate, 4),
        "category_match_score": round(match_score, 4),
        "in_store_conversion_rate": round(in_store_rate, 4),
        "order_conversion_rate": round(order_rate, 4),
        "demand_lift_from_subsidy": round(demand_lift, 4),
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": project.price_elasticity,
        "category_influence_factor": project.category_influence_factor,
        "exposed_customers": round(exposed_customers, 2),
        "customer_unit_price": round(customer_unit_price, 4),
        "predicted_daily_orders": round(predicted_orders, 4),
        "daily_orders_by_period": {k: v["meanDailyOrders"] for k, v in curves.items()},
        "volume_curves": curves,
    }
