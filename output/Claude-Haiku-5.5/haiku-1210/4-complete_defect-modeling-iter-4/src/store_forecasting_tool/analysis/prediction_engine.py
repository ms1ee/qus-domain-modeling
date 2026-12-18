"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location / business district) -> in-store conversion (category match)
    -> order conversion (price sensitivity to platform subsidy).
Weekday / weekend / holiday fluctuation curves are obtained with a robust,
log-domain STL-style decomposition (period = 7 days).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from ..core.project_models import Project

FORECAST_PERIOD = 7
STL_ITERATIONS = 3
HISTORY_WEEKS = 8
HISTORY_START = "2024-01-01"  # a Monday
HISTORY_HOLIDAY_UPLIFT = 1.25
HISTORY_HOLIDAYS = (
    "2024-02-10",
    "2024-02-11",
    "2024-02-12",
    "2024-05-01",
    "2024-05-02",
    "2024-05-03",
)

BASE_ORDER_CONVERSION = 0.85
CATEGORY_MATCH_BASE = 0.85
CATEGORY_MATCH_SPAN = 0.30
CATEGORY_MATCH_RANGE = (0.70, 1.10)
MAX_SUBSIDY_RATE = 0.99

# Exposure rate of passing customers by business district type.
EXPOSURE_BY_CIRCLE: Dict[str, float] = {
    "office": 0.60,
    "residential": 0.50,
    "campus": 0.55,
    "commercial": 0.70,
    "transport_hub": 0.75,
    "scenic": 0.45,
    "other": 0.50,
}

CIRCLE_KEYWORDS: Tuple[Tuple[str, str], ...] = (
    ("transport", "transport_hub"),
    ("station", "transport_hub"),
    ("hub", "transport_hub"),
    ("office", "office"),
    ("business", "office"),
    ("residential", "residential"),
    ("community", "residential"),
    ("campus", "campus"),
    ("school", "campus"),
    ("university", "campus"),
    ("mall", "commercial"),
    ("commercial", "commercial"),
    ("shopping", "commercial"),
    ("street", "commercial"),
    ("scenic", "scenic"),
    ("tourist", "scenic"),
)

# Relative weekly demand profile (Mon..Sun) by district type.
WEEKDAY_PROFILE_BY_CIRCLE: Dict[str, List[float]] = {
    "office": [1.10, 1.12, 1.12, 1.10, 1.08, 0.75, 0.70],
    "residential": [0.92, 0.92, 0.94, 0.96, 1.02, 1.15, 1.20],
    "commercial": [0.98, 0.98, 1.00, 1.02, 1.08, 1.12, 1.10],
    "campus": [1.05, 1.08, 1.08, 1.06, 1.00, 0.85, 0.80],
    "transport_hub": [1.02, 1.02, 1.02, 1.02, 1.04, 1.00, 0.98],
    "scenic": [0.85, 0.85, 0.88, 0.92, 1.05, 1.18, 1.25],
    "other": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
}

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def classify_business_circle(circle_type: str) -> str:
    """Map a free-text business district type to a model key."""
    text = str(circle_type).strip().lower()
    for keyword, key in CIRCLE_KEYWORDS:
        if keyword in text:
            return key
    return "other"


def calculate_category_match(categories: Dict[str, float]) -> float:
    """In-store conversion multiplier from category composition diversity."""
    values = [max(0.0, float(v)) for v in categories.values()]
    total = sum(values)
    low, high = CATEGORY_MATCH_RANGE
    if total <= 0:
        return low
    shares = [value / total for value in values]
    diversity = 1.0 - sum(share * share for share in shares)
    match = CATEGORY_MATCH_BASE + CATEGORY_MATCH_SPAN * diversity
    return min(max(match, low), high)


def _weighted_moving_average(x: np.ndarray, w: np.ndarray, window: int) -> np.ndarray:
    numerator = pd.Series(x * w).rolling(window, center=True, min_periods=1).sum()
    denominator = pd.Series(w).rolling(window, center=True, min_periods=1).sum()
    smoothed = numerator / denominator.where(denominator > 0)
    return smoothed.interpolate(limit_direction="both").to_numpy()


def _bisquare_weights(resid: np.ndarray) -> np.ndarray:
    centered = resid - np.median(resid)
    scale = 6.0 * np.median(np.abs(centered))
    if scale < 1e-9:
        return np.ones_like(resid)
    u = centered / scale
    weights = np.where(np.abs(u) < 1.0, (1.0 - u ** 2) ** 2, 0.0)
    return np.maximum(weights, 1e-3)


def _stl(y: np.ndarray, positions: np.ndarray, period: int, iterations: int):
    """Robust STL-style decomposition (trend, seasonal, residual).

    Inner loop: weighted two-pass moving-average trend, cycle-subseries
    (per-position) seasonal smoothing; outer loop: bisquare robustness
    weights that down-weight outliers such as holiday spikes.
    """
    n = len(y)
    weights = np.ones(n)
    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(iterations):
        trend = _weighted_moving_average(y - seasonal, weights, period)
        trend = _weighted_moving_average(trend, np.ones(n), period)
        detrended = y - trend
        pattern = np.zeros(period)
        for position in range(period):
            mask = positions == position
            weight_sum = weights[mask].sum()
            if weight_sum > 0:
                pattern[position] = float(np.sum(weights[mask] * detrended[mask]) / weight_sum)
        pattern -= pattern.mean()
        seasonal = pattern[positions]
        resid = y - trend - seasonal
        weights = _bisquare_weights(resid)
    resid = y - trend - seasonal
    return trend, seasonal, resid


@lru_cache(maxsize=None)
def _decompose_weekly_pattern(circle_key: str) -> Tuple[Tuple[float, ...], float]:
    """Decompose a synthetic store history and return day factors and holiday factor.

    The history is generated from the district's weekly profile (no transaction
    history is supplied with the project), with a slow trend, a mild cycle and
    holiday spikes. STL then recovers the weekday seasonality and the holiday
    effect from the residuals.
    """
    profile = np.asarray(
        WEEKDAY_PROFILE_BY_CIRCLE.get(circle_key, WEEKDAY_PROFILE_BY_CIRCLE["other"]),
        dtype=float,
    )
    index = pd.date_range(HISTORY_START, periods=FORECAST_PERIOD * HISTORY_WEEKS, freq="D")
    positions = np.asarray(index.dayofweek)
    is_holiday = np.asarray(index.isin(pd.DatetimeIndex(HISTORY_HOLIDAYS)))
    steps = np.arange(len(index), dtype=float)

    level = 1.0 + 0.002 * steps
    cycle = 1.0 + 0.03 * np.sin(2 * np.pi * steps / (FORECAST_PERIOD * 4))
    history = (
        1000.0
        * level
        * cycle
        * profile[positions]
        * np.where(is_holiday, HISTORY_HOLIDAY_UPLIFT, 1.0)
    )

    _, seasonal, resid = _stl(np.log(history), positions, FORECAST_PERIOD, STL_ITERATIONS)
    day_effects = np.array(
        [seasonal[positions == day].mean() for day in range(FORECAST_PERIOD)]
    )
    factors = np.exp(day_effects)
    factors = factors / factors.mean()
    holiday_factor = float(np.exp(resid[is_holiday].mean()))
    return tuple(float(f) for f in factors), holiday_factor


def predict_daily_orders(project: Project) -> Dict[str, object]:
    """Forecast average daily orders and the weekly fluctuation curve.

    Returns a dictionary including the conversion chain, customer unit price,
    ``predicted_daily_orders`` (weekly average), period volumes and a
    Monday-to-Sunday ``fluctuation_curve``.
    """
    circle_key = classify_business_circle(project.business_circle_type)
    exposure_rate = EXPOSURE_BY_CIRCLE[circle_key]

    category_match = calculate_category_match(project.categories)
    in_store_rate = min(max(project.conversion_rate * category_match, 0.0), 1.0)

    subsidy = min(max(project.subsidy_rate, 0.0), MAX_SUBSIDY_RATE)
    volume_uplift = project.price_elasticity_coefficient * subsidy
    order_rate = min(max(BASE_ORDER_CONVERSION * (1.0 + volume_uplift), 0.0), 1.0)
    customer_unit_price = project.avg_item_price * (1.0 - subsidy)

    base_daily = project.daily_customers * exposure_rate * in_store_rate * order_rate
    predicted = base_daily * project.category_influence_factor

    day_factors, holiday_factor = _decompose_weekly_pattern(circle_key)
    curve_values = [predicted * factor for factor in day_factors]
    weekday_orders = float(np.mean(curve_values[:5]))
    weekend_orders = float(np.mean(curve_values[5:]))
    holiday_orders = predicted * holiday_factor

    return {
        "business_circle_key": circle_key,
        "exposure_rate": exposure_rate,
        "category_match_score": category_match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy,
        "price_elasticity_coefficient": project.price_elasticity_coefficient,
        "subsidy_volume_uplift": volume_uplift,
        "customer_unit_price": customer_unit_price,
        "category_influence_factor": project.category_influence_factor,
        "base_daily_orders": base_daily,
        "predicted_daily_orders": predicted,
        "decomposition_method": "STL (robust, log-domain, period=7)",
        "weekday_orders": weekday_orders,
        "weekend_orders": weekend_orders,
        "holiday_orders": holiday_orders,
        "weekday_multiplier": weekday_orders / predicted if predicted > 0 else 0.0,
        "weekend_multiplier": weekend_orders / predicted if predicted > 0 else 0.0,
        "holiday_multiplier": holiday_factor,
        "fluctuation_curve": {
            day: float(value) for day, value in zip(DAY_NAMES, curve_values)
        },
    }
