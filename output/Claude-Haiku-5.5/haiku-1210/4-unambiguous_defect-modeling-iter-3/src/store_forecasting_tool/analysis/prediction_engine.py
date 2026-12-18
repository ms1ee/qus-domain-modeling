"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor)
      -> in-store conversion (category match and influence factor)
      -> order conversion (price sensitivity under platform subsidy)

Daily fluctuation curves for weekdays, weekends and holidays are produced with a
lightweight STL-style decomposition (trend by centered moving average, seasonal
component by phase averaging, iterated) implemented with the standard library.
"""

from __future__ import annotations

import math
from typing import Any

from ..core.project_models import Project

LOCATION_EXPOSURE_FACTORS: dict[str, float] = {
    "commercial": 1.00,
    "office": 1.10,
    "business": 1.10,
    "residential": 0.80,
    "university": 1.05,
    "campus": 1.05,
    "tourist": 1.15,
    "transit": 1.20,
    "transport hub": 1.20,
    "mixed": 0.95,
}
DEFAULT_LOCATION_FACTOR = 0.90
BASE_EXPOSURE_RATE = 0.60
BASE_IN_STORE_CONVERSION = 0.30
DEFAULT_CATEGORY_MATCH = 0.60
WEEKLY_PROFILE_TEMPLATE = (0.92, 0.94, 0.95, 0.97, 1.02, 1.18, 1.12)  # Monday .. Sunday
HISTORY_WEEKS = 8
STL_PERIOD = 7
STL_ITERATIONS = 3
HOLIDAY_UPLIFT = 1.30
HOLIDAY_DAYS = 3
WEEKDAY_INDICES = tuple(range(0, 5))
WEEKEND_INDICES = tuple(range(5, 7))


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Return the exposure multiplier for a business district type."""
    key = (business_circle_type or "").strip().lower()
    return LOCATION_EXPOSURE_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def exposure_rate(project: Project) -> float:
    """Step 1: share of passing customers exposed to the store."""
    return _clamp(BASE_EXPOSURE_RATE * location_factor(project.business_circle_type), 0.0, 1.0)


def category_match_score(categories: dict[str, float]) -> float:
    """Category match score in [0.6, 1.0] based on the diversity of the category mix."""
    positive = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(positive)
    if total <= 0:
        return DEFAULT_CATEGORY_MATCH
    shares = [v / total for v in positive]
    diversity = 1.0 - sum(s * s for s in shares)
    return _clamp(DEFAULT_CATEGORY_MATCH + 0.4 * diversity, 0.0, 1.0)


def in_store_conversion_rate(project: Project) -> float:
    """Step 2: share of exposed customers who enter the store (category match)."""
    match = category_match_score(project.categories)
    return _clamp(BASE_IN_STORE_CONVERSION * match * project.category_influence, 0.0, 1.0)


def subsidy_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand multiplier caused by a platform subsidy lowering the customer price.

    Price elasticity model: %change in demand = elasticity * (-%change in price).
    """
    return max(0.0, 1.0 + elasticity * subsidy_rate)


def customer_unit_price(project: Project) -> float:
    """Customer-facing unit price after the platform subsidy."""
    subsidy = _clamp(project.subsidy_rate, 0.0, 1.0)
    return project.avg_item_price * (1.0 - subsidy)


def order_conversion_rate(project: Project) -> float:
    """Step 3: share of in-store customers who place an order (price sensitivity)."""
    subsidy = _clamp(project.subsidy_rate, 0.0, 1.0)
    multiplier = subsidy_demand_multiplier(subsidy, project.price_elasticity)
    return _clamp(project.conversion_rate * multiplier, 0.0, 1.0)


def _centered_moving_average(values: list[float], window: int) -> list[float]:
    half = window // 2
    n = len(values)
    result: list[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        result.append(sum(values[lo:hi]) / (hi - lo))
    return result


def stl_decompose(series: list[float], period: int = STL_PERIOD,
                  iterations: int = STL_ITERATIONS) -> dict[str, list[float]]:
    """STL-style additive decomposition into trend, seasonal and remainder components."""
    n = len(series)
    if period < 2 or n < 2 * period:
        raise ValueError("series must contain at least two full periods")
    seasonal = [0.0] * n
    trend = [0.0] * n
    for _ in range(iterations):
        deseasonalised = [series[i] - seasonal[i] for i in range(n)]
        trend = _centered_moving_average(deseasonalised, period)
        detrended = [series[i] - trend[i] for i in range(n)]
        phase_means: list[float] = []
        for p in range(period):
            values = detrended[p::period]
            phase_means.append(sum(values) / len(values))
        centre = sum(phase_means) / period
        phase_means = [m - centre for m in phase_means]
        seasonal = [phase_means[i % period] for i in range(n)]
    remainder = [series[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "remainder": remainder}


def _build_history(base_orders: float) -> list[float]:
    """Deterministic simulated order history used as the STL input."""
    total_days = HISTORY_WEEKS * 7
    return [
        base_orders * WEEKLY_PROFILE_TEMPLATE[t % 7] * (1.0 + 0.01 * math.sin(0.9 * t))
        for t in range(total_days)
    ]


def seasonal_profile(base_orders: float) -> list[float]:
    """Weekly seasonal index (Monday..Sunday), normalized to mean 1, derived via STL."""
    if base_orders <= 0:
        return [1.0] * STL_PERIOD
    history = _build_history(base_orders)
    parts = stl_decompose(history, STL_PERIOD)
    level = sum(history) / len(history)
    profile = [1.0 + s / level for s in parts["seasonal"][:STL_PERIOD]]
    mean = sum(profile) / len(profile)
    return [p / mean for p in profile]


def build_fluctuation_curves(base_orders: float, profile: list[float]) -> dict[str, dict[str, Any]]:
    """Daily order volume curves for weekday, weekend and holiday periods."""
    weekday = [round(base_orders * profile[i], 2) for i in WEEKDAY_INDICES]
    weekend = [round(base_orders * profile[i], 2) for i in WEEKEND_INDICES]
    weekend_level = sum(profile[i] for i in WEEKEND_INDICES) / len(WEEKEND_INDICES)
    holiday = [
        round(base_orders * weekend_level * HOLIDAY_UPLIFT * (1.0 - 0.03 * k), 2)
        for k in range(HOLIDAY_DAYS)
    ]
    return {
        "weekday": {"method": "STL", "values": weekday},
        "weekend": {"method": "STL", "values": weekend},
        "holiday": {"method": "STL", "values": holiday},
    }


def predict_daily_orders(project: Project) -> dict[str, Any]:
    """Forecast average daily orders through the three-tier conversion chain.

    Returns:
        Dictionary with the intermediate rates, the subsidy-adjusted customer unit price,
        the predicted average daily orders, the weekly seasonal profile and the
        fluctuation curves for weekday, weekend and holiday periods.
    """
    exp = exposure_rate(project)
    exposed = max(0.0, float(project.daily_customers)) * exp
    in_store = in_store_conversion_rate(project)
    order_conv = order_conversion_rate(project)
    base_orders = exposed * in_store * order_conv
    profile = seasonal_profile(base_orders)
    subsidy = _clamp(project.subsidy_rate, 0.0, 1.0)

    return {
        "exposure_rate": round(exp, 4),
        "exposed_customers": round(exposed, 2),
        "category_match_score": round(category_match_score(project.categories), 4),
        "category_influence": float(project.category_influence),
        "in_store_conversion_rate": round(in_store, 4),
        "subsidy_rate": float(subsidy),
        "price_elasticity": float(project.price_elasticity),
        "demand_multiplier": round(subsidy_demand_multiplier(subsidy, project.price_elasticity), 4),
        "order_conversion_rate": round(order_conv, 4),
        "customer_unit_price": round(customer_unit_price(project), 2),
        "predicted_daily_orders": round(base_orders, 2),
        "seasonal_profile": [round(p, 4) for p in profile],
        "fluctuation_curves": build_fluctuation_curves(base_orders, profile),
    }
