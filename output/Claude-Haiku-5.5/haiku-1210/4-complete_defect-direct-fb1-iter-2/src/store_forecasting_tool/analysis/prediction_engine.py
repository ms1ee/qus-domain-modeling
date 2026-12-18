"""Three-tier order volume forecasting with STL-based period fluctuation curves."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Any

from ..core.constants import BUSINESS_CIRCLE_TYPES, DEFAULT_LOCATION_FACTOR
from .time_series import stl_decompose

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKLY_PATTERN = (0.90, 0.92, 0.95, 0.98, 1.05, 1.22, 1.18)  # Mon..Sun demand shape
HOLIDAY_UPLIFT = 1.30
ORDER_BASE_CONVERSION = 0.85
CATEGORY_MATCH_BASE = 0.85
CATEGORY_MATCH_SPAN = 0.30
SYNTHETIC_WEEKS = 8


@dataclass
class ForecastParameters:
    """Adjustable forecasting variables."""

    subsidy_rate: float = 0.05        # platform subsidy rate applied to customer price
    price_elasticity: float = 1.5     # price elasticity coefficient
    category_influence: float = 1.0   # category structure influence factor


FORECAST_PARAMETER_RANGES: dict[str, tuple[float, float]] = {
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.1, 3.0),
}

_PARAMS = ForecastParameters()


def get_forecast_parameters() -> dict[str, float]:
    return asdict(_PARAMS)


def set_forecast_parameter(name: str, value: float) -> None:
    if name not in FORECAST_PARAMETER_RANGES:
        raise KeyError(f"Unknown forecast parameter: {name}")
    lo, hi = FORECAST_PARAMETER_RANGES[name]
    number = float(value)
    if not lo <= number <= hi:
        raise ValueError(f"{name} must be between {lo} and {hi}")
    setattr(_PARAMS, name, number)


def reset_forecast_parameters() -> None:
    for key, value in asdict(ForecastParameters()).items():
        setattr(_PARAMS, key, value)


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    return BUSINESS_CIRCLE_TYPES.get(str(business_circle_type).strip().lower(), DEFAULT_LOCATION_FACTOR)


def category_match_score(categories: dict) -> float:
    """Category match score in [0.85, 1.15] based on normalized entropy of category mix."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    if not values:
        return CATEGORY_MATCH_BASE
    total = sum(values)
    probs = [v / total for v in values]
    if len(probs) == 1:
        normalized = 0.0
    else:
        entropy = -sum(p * math.log(p) for p in probs)
        normalized = entropy / math.log(len(probs))
    return CATEGORY_MATCH_BASE + CATEGORY_MATCH_SPAN * normalized


def _clip(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _synthetic_history(weeks: int) -> list[float]:
    """Deterministic historical daily order series used to learn the weekly pattern."""
    series = []
    for i in range(weeks * 7):
        trend = 1.0 + 0.001 * i
        weekly = WEEKLY_PATTERN[i % 7]
        wobble = 1.0 + 0.02 * math.sin(2.0 * math.pi * i / 9.0)
        series.append(100.0 * trend * weekly * wobble)
    return series


@lru_cache(maxsize=1)
def _weekly_factors() -> tuple[float, ...]:
    """Mean-one day-of-week factors (Mon..Sun) estimated with STL decomposition."""
    series = _synthetic_history(SYNTHETIC_WEEKS)
    seasonal = stl_decompose(series, period=7)["seasonal"]
    level = sum(series) / len(series)
    raw = []
    for k in range(7):
        phase = [seasonal[i] for i in range(k, len(series), 7)]
        raw.append((level + sum(phase) / len(phase)) / level)
    mean = sum(raw) / 7.0
    return tuple(r / mean for r in raw)


def predict_daily_orders(project: Any) -> dict:
    """Forecast average daily orders via exposure -> in-store conversion -> order conversion."""
    params = _PARAMS

    # Tier 1: exposure from location factors.
    loc = location_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * loc

    # Tier 2: in-store conversion from category match.
    match = category_match_score(project.categories)
    in_store = _clip(
        float(project.conversion_rate) * match * params.category_influence, 0.0, 1.0
    )

    # Tier 3: order conversion from price sensitivity to platform subsidy.
    subsidy = params.subsidy_rate
    uplift = 1.0 + params.price_elasticity * subsidy
    order_conversion = _clip(ORDER_BASE_CONVERSION * uplift, 0.0, 1.0)
    effective_unit_price = float(project.avg_item_price) * (1.0 - subsidy)

    daily_orders = exposure * in_store * order_conversion

    # Time-period fluctuation curves from STL-based weekly factors.
    factors = _weekly_factors()
    daily_profile = {DAY_NAMES[i]: daily_orders * factors[i] for i in range(7)}
    weekday_orders = daily_orders * sum(factors[0:5]) / 5.0
    weekend_orders = daily_orders * (factors[5] + factors[6]) / 2.0
    holiday_orders = weekend_orders * HOLIDAY_UPLIFT

    return {
        "predicted_daily_orders": daily_orders,
        "exposure": exposure,
        "location_factor": loc,
        "in_store_conversion": in_store,
        "category_match": match,
        "order_conversion": order_conversion,
        "effective_unit_price": effective_unit_price,
        "subsidy_rate": subsidy,
        "price_elasticity": params.price_elasticity,
        "category_influence": params.category_influence,
        "weekly_factors": dict(zip(DAY_NAMES, factors)),
        "fluctuation_curves": {
            "daily_profile": daily_profile,
            "period_orders": {
                "weekday": weekday_orders,
                "weekend": weekend_orders,
                "holiday": holiday_orders,
            },
        },
    }
