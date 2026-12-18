"""Three-tier order volume forecasting engine.

Chain: exposure prediction (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy). Demand curves for weekday,
weekend and holiday periods are produced with STL decomposition.
"""

from __future__ import annotations

import math

from ..core.project_models import Project
from .time_series import stl_decompose

EXPOSURE_PER_CUSTOMER = 10.0
BASE_ORDER_CONVERSION = 0.35
CATEGORY_MATCH_BASE = 0.8
CATEGORY_MATCH_SPAN = 0.4
LOCATION_FACTORS: dict[str, float] = {
    "commercial": 1.20,
    "business": 1.20,
    "office": 1.15,
    "tourist": 1.25,
    "transport": 1.20,
    "university": 1.05,
    "campus": 1.05,
    "mixed": 1.00,
    "residential": 0.95,
    "community": 0.95,
}
DEFAULT_LOCATION_FACTOR = 1.0
WEEKDAY_PATTERN = (1.00, 1.00, 1.02, 1.05, 1.12, 1.30, 1.22)  # Monday .. Sunday
HOLIDAY_MULTIPLIER = 1.40
HOLIDAY_DAYS = (12, 13, 14, 40)
SYNTHETIC_WEEKS = 8
DECOMPOSITION_PERIOD = 7


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(project: Project) -> float:
    """Exposure multiplier derived from the business district type."""
    text = (project.business_circle_type or "").strip().lower()
    for key, factor in LOCATION_FACTORS.items():
        if key in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match_score(categories: dict[str, float]) -> float:
    """Score in [0.8, 1.2] rewarding balanced (diverse) category structures."""
    props = [float(v) for v in categories.values() if float(v) > 0]
    if len(props) <= 1:
        return CATEGORY_MATCH_BASE
    total = sum(props)
    probs = [p / total for p in props]
    entropy = -sum(p * math.log(p) for p in probs)
    diversity = entropy / math.log(len(probs))
    return CATEGORY_MATCH_BASE + CATEGORY_MATCH_SPAN * diversity


def subsidy_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Constant-elasticity demand multiplier after a price cut of subsidy_rate."""
    subsidy = _clamp(subsidy_rate, 0.0, 0.95)
    return (1.0 - subsidy) ** (-elasticity)


def _demand_curves(base_orders: float) -> tuple[dict[str, float], list[float]]:
    """Build weekday/weekend/holiday daily order curves with STL decomposition."""
    if base_orders <= 0:
        return {"weekday": 0.0, "weekend": 0.0, "holiday": 0.0}, [0.0] * 7

    n = SYNTHETIC_WEEKS * DECOMPOSITION_PERIOD
    series: list[float] = []
    kinds: list[str] = []
    weekdays: list[int] = []
    for i in range(n):
        dow = i % 7
        if i in HOLIDAY_DAYS:
            kind, multiplier = "holiday", HOLIDAY_MULTIPLIER
        else:
            kind = "weekend" if dow >= 5 else "weekday"
            multiplier = 1.0
        noise = 1.0 + 0.03 * math.sin(1.3 * i) + 0.01 * math.cos(2.1 * i)
        growth = 1.0 + 0.002 * i
        series.append(base_orders * WEEKDAY_PATTERN[dow] * multiplier * noise * growth)
        kinds.append(kind)
        weekdays.append(dow)

    trend, _seasonal, _residual = stl_decompose(series, period=DECOMPOSITION_PERIOD)
    ratios = [series[i] / max(trend[i], 1e-9) for i in range(n)]
    scale = base_orders / (sum(ratios) / n)

    buckets: dict[str, list[float]] = {"weekday": [], "weekend": [], "holiday": []}
    by_weekday: list[list[float]] = [[] for _ in range(7)]
    for ratio, kind, dow in zip(ratios, kinds, weekdays):
        buckets[kind].append(ratio)
        by_weekday[dow].append(ratio)

    curves = {k: scale * sum(v) / len(v) for k, v in buckets.items() if v}
    weekday_index = [scale * sum(v) / len(v) if v else 0.0 for v in by_weekday]
    return curves, weekday_index


def predict_daily_orders(project: Project) -> dict:
    """Run the three-tier forecasting chain and return the forecast details."""
    loc = location_factor(project)
    match = category_match_score(project.categories)

    exposure = project.daily_customers * EXPOSURE_PER_CUSTOMER * loc
    in_store_rate = _clamp(
        project.conversion_rate * match * project.category_influence_factor, 0.0, 1.0
    )
    subsidy_multiplier = subsidy_demand_multiplier(project.subsidy_rate, project.price_elasticity)
    customer_unit_price = project.avg_item_price * (1.0 - _clamp(project.subsidy_rate, 0.0, 0.95))
    order_rate = _clamp(BASE_ORDER_CONVERSION * subsidy_multiplier, 0.0, 1.0)

    in_store_visits = exposure * in_store_rate
    daily_orders = in_store_visits * order_rate

    curves, weekday_index = _demand_curves(daily_orders)

    return {
        "exposure_count": int(round(exposure)),
        "location_factor": loc,
        "category_match_score": match,
        "category_influence_factor": project.category_influence_factor,
        "in_store_conversion_rate": in_store_rate,
        "price_sensitivity": project.price_elasticity,
        "subsidy_rate": project.subsidy_rate,
        "subsidy_demand_multiplier": subsidy_multiplier,
        "customer_unit_price": customer_unit_price,
        "order_conversion_rate": order_rate,
        "average_daily_orders": daily_orders,
        "demand_curves": curves,
        "weekday_index": weekday_index,
        "decomposition_method": f"STL (period={DECOMPOSITION_PERIOD})",
    }
