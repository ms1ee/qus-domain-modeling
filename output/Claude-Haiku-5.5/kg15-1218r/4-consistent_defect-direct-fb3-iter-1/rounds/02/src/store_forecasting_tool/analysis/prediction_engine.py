"""Order volume forecasting engine.

Conversion chain:
    exposure (location factor)
      -> in-store conversion (category match)
      -> order conversion (price sensitivity under platform subsidy)
Day-type order fluctuation is derived with an STL-style decomposition
(trend + cycle-subseries seasonal + residual), implemented without statsmodels.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Dict, List, Sequence

from ..core.project_models import Project

EXPOSURE_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "transport_hub": 1.25,
    "office": 1.10,
    "tourist": 1.15,
    "campus": 1.05,
    "mixed": 1.00,
    "residential": 0.95,
}
DEFAULT_EXPOSURE_FACTOR = 1.0
BASE_ORDER_CONVERSION = 0.85
MAX_ORDER_CONVERSION = 0.95
CATEGORY_MATCH_FLOOR = 0.80
CATEGORY_MATCH_SPAN = 0.30
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKLY_DEMAND_PROFILE = (1.00, 1.00, 1.02, 1.05, 1.20, 1.35, 1.25)
TREND_GROWTH_PER_WEEK = 0.005
SYNTHETIC_WEEKS = 8
STL_PERIOD = 7
STL_ITERATIONS = 5
HOLIDAY_UPLIFT = 1.25


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _moving_average(values: Sequence[float], window: int) -> List[float]:
    """Centred moving average with shrinking windows at the edges."""
    n = len(values)
    half = window // 2
    result: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        result.append(sum(values[lo:hi]) / (hi - lo))
    return result


def stl_decompose(series: Sequence[float], period: int = STL_PERIOD,
                  iterations: int = STL_ITERATIONS) -> Dict[str, List[float]]:
    """STL-style additive decomposition into trend, seasonal and residual parts."""
    n = len(series)
    if n < 2 * period:
        raise ValueError("series must span at least two full periods")
    seasonal = [0.0] * n
    trend = [0.0] * n
    for _ in range(iterations):
        deseasonalised = [y - s for y, s in zip(series, seasonal)]
        trend = _moving_average(_moving_average(deseasonalised, period), period)
        detrended = [y - t for y, t in zip(series, trend)]
        phase_means: List[float] = []
        for p in range(period):
            values = detrended[p::period]
            phase_means.append(sum(values) / len(values))
        centre = sum(phase_means) / period
        phase_means = [m - centre for m in phase_means]
        seasonal = [phase_means[i % period] for i in range(n)]
    residual = [y - t - s for y, t, s in zip(series, trend, seasonal)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


@lru_cache(maxsize=1)
def _weekly_multipliers() -> tuple:
    """Derive normalised weekday multipliers (Mon..Sun) by decomposing a synthetic series."""
    series = [
        WEEKLY_DEMAND_PROFILE[i % STL_PERIOD] * (1.0 + TREND_GROWTH_PER_WEEK * (i // STL_PERIOD))
        for i in range(STL_PERIOD * SYNTHETIC_WEEKS)
    ]
    parts = stl_decompose(series)
    trend_level = sum(parts["trend"]) / len(parts["trend"])
    raw = [1.0 + parts["seasonal"][p] / trend_level for p in range(STL_PERIOD)]
    mean = sum(raw) / STL_PERIOD
    return tuple(r / mean for r in raw)


def compute_fluctuation_curve() -> Dict[str, object]:
    """Order volume fluctuation multipliers for weekdays, weekends and holidays."""
    profile = _weekly_multipliers()
    weekday = sum(profile[0:5]) / 5
    weekend = sum(profile[5:7]) / 2
    holiday = weekend * HOLIDAY_UPLIFT
    return {
        "weekly_profile": {DAY_NAMES[i]: round(profile[i], 4) for i in range(STL_PERIOD)},
        "weekday": round(weekday, 4),
        "weekend": round(weekend, 4),
        "holiday": round(holiday, 4),
    }


def category_match_score(categories: Dict[str, float]) -> float:
    """Category match score in [0.8, 1.1] based on the Simpson diversity of the mix."""
    values = [max(0.0, float(v)) for v in (categories or {}).values()]
    total = sum(values)
    if total <= 0:
        return CATEGORY_MATCH_FLOOR + CATEGORY_MATCH_SPAN / 2
    shares = [v / total for v in values]
    n = len(shares)
    if n <= 1:
        return CATEGORY_MATCH_FLOOR
    diversity = 1.0 - sum(s * s for s in shares)
    normalised = diversity / (1.0 - 1.0 / n)
    return CATEGORY_MATCH_FLOOR + CATEGORY_MATCH_SPAN * _clamp(normalised, 0.0, 1.0)


def exposure_factor(business_circle_type: str) -> float:
    """Location-based exposure factor for the business district type."""
    return EXPOSURE_FACTORS.get(str(business_circle_type).strip().lower(), DEFAULT_EXPOSURE_FACTOR)


def order_conversion_rate(avg_item_price: float, subsidy_rate: float, elasticity: float) -> tuple:
    """Return (order conversion rate, customer unit price) under a platform subsidy.

    The subsidy lowers the customer unit price by ``subsidy_rate``; with price
    elasticity ``elasticity`` this lifts the order conversion proportionally.
    """
    customer_price = avg_item_price * (1.0 - subsidy_rate)
    uplift = elasticity * subsidy_rate
    rate = min(MAX_ORDER_CONVERSION, BASE_ORDER_CONVERSION * (1.0 + uplift))
    return rate, customer_price


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and the day-type fluctuation for a project."""
    exposure = exposure_factor(project.business_circle_type)
    exposed_customers = float(project.daily_customers) * exposure

    cat_match = category_match_score(project.categories)
    in_store_conversion = _clamp(float(project.conversion_rate) * cat_match, 0.0, 1.0)
    in_store_customers = exposed_customers * in_store_conversion

    order_rate, customer_price = order_conversion_rate(
        float(project.avg_item_price),
        float(project.platform_subsidy_rate),
        float(project.price_elasticity),
    )
    base_daily_orders = in_store_customers * order_rate
    predicted = base_daily_orders * float(project.category_influence_factor)

    curve = compute_fluctuation_curve()
    daily_by_type = {
        "weekday": predicted * float(curve["weekday"]),
        "weekend": predicted * float(curve["weekend"]),
        "holiday": predicted * float(curve["holiday"]),
    }
    return {
        "predicted_daily_orders": predicted,
        "base_daily_orders": base_daily_orders,
        "exposed_customers": exposed_customers,
        "exposure_factor": exposure,
        "in_store_conversion": in_store_conversion,
        "category_match": cat_match,
        "order_conversion": order_rate,
        "customer_unit_price": customer_price,
        "subsidy_rate": float(project.platform_subsidy_rate),
        "price_elasticity": float(project.price_elasticity),
        "category_influence_factor": float(project.category_influence_factor),
        "fluctuation_curve": curve,
        "daily_orders_by_day_type": daily_by_type,
    }
