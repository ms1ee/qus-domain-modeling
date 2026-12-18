"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price elasticity of platform subsidy)

Order volume fluctuation curves are produced with an STL-style decomposition
(trend + seasonal + residual, computed iteratively with pandas). The
decomposition is applied to a deterministic 28-day history built from the
forecast average, yielding weekday, weekend and holiday curves over the
operating hours.
"""

from __future__ import annotations

import math
from statistics import mean
from typing import TYPE_CHECKING, Any

import pandas as pd

if TYPE_CHECKING:
    from ..core.project_models import Project

LOCATION_EXPOSURE_FACTORS: dict[str, float] = {
    "commercial": 1.00,
    "office": 0.90,
    "residential": 0.80,
    "university": 1.10,
    "tourist": 1.20,
    "transit": 1.05,
    "community": 0.85,
}
BASE_EXPOSURE_RATE = 0.60
BASE_ORDER_CONVERSION_RATE = 0.50
REFERENCE_CUSTOMER_PRICE = 40.0
PRICE_SENSITIVITY_EXPONENT = 0.5
CATEGORY_MATCH_BASE = 0.85
CATEGORY_MATCH_SPAN = 0.30

HISTORY_DAYS = 28
# Raw demand pattern Monday..Sunday used to build the synthetic history.
WEEKLY_INDEX_TEMPLATE: tuple[float, ...] = (1.00, 1.00, 1.00, 1.00, 1.05, 1.20, 1.15)
HOLIDAY_UPLIFT = 1.20
OPERATING_HOURS: tuple[int, ...] = tuple(range(10, 22))
HOUR_WEIGHTS: dict[int, float] = {
    10: 0.5, 11: 1.2, 12: 2.0, 13: 1.6, 14: 0.8, 15: 0.6,
    16: 0.7, 17: 1.3, 18: 2.0, 19: 2.2, 20: 1.4, 21: 0.6,
}
STL_ITERATIONS = 2
PERIOD_TYPES: tuple[str, ...] = ("weekday", "weekend", "holiday")


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def estimate_exposure_rate(project: "Project") -> float:
    """Exposure rate derived from the business district type (location factor)."""
    circle = project.business_circle_type.strip().lower()
    factor = 1.0
    for key, value in LOCATION_EXPOSURE_FACTORS.items():
        if key in circle:
            factor = value
            break
    return _clamp(BASE_EXPOSURE_RATE * factor, 0.0, 1.0)


def estimate_category_match(project: "Project") -> float:
    """Category match score from the diversity of the category mix (normalised entropy)."""
    ratios = [ratio for ratio in project.categories.values() if ratio > 0]
    total = sum(ratios)
    count = len(ratios)
    if count <= 1 or total <= 0:
        diversity = 0.0
    else:
        probabilities = [ratio / total for ratio in ratios]
        entropy = -sum(p * math.log(p) for p in probabilities)
        diversity = entropy / math.log(count)
    return CATEGORY_MATCH_BASE + CATEGORY_MATCH_SPAN * diversity


def calculate_subsidy_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand multiplier from a platform subsidy under a linear price elasticity model."""
    return 1.0 + elasticity * subsidy_rate


def stl_decompose(values: list[float], period: int, iterations: int = STL_ITERATIONS) -> dict[str, list[float]]:
    """STL-style additive decomposition into trend, seasonal and residual components."""
    series = pd.Series([float(value) for value in values], dtype=float)
    n = len(series)
    if period < 2 or n < 2 * period:
        raise ValueError("STL decomposition needs at least two full seasonal periods of data")

    positions = [index % period for index in range(n)]
    seasonal = pd.Series(0.0, index=series.index)
    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    for _ in range(max(1, iterations)):
        deseasonalised = series - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        detrended = series - trend
        grouped = detrended.groupby(positions).mean()
        cycle = [float(grouped.loc[position]) for position in range(period)]
        centre = sum(cycle) / period
        cycle = [value - centre for value in cycle]
        seasonal = pd.Series([cycle[position] for position in positions], index=series.index)
    residual = series - trend - seasonal
    return {
        "trend": [float(value) for value in trend],
        "seasonal": [float(value) for value in seasonal],
        "residual": [float(value) for value in residual],
    }


def _synthetic_daily_history(average_daily_orders: float, days: int = HISTORY_DAYS) -> list[float]:
    """Deterministic daily order history whose mean equals the average daily orders."""
    mean_index = sum(WEEKLY_INDEX_TEMPLATE) / len(WEEKLY_INDEX_TEMPLATE)
    return [
        average_daily_orders * WEEKLY_INDEX_TEMPLATE[day % 7] / mean_index * (1.0 + 0.02 * math.sin(day))
        for day in range(days)
    ]


def _derive_weekly_factors(daily_history: list[float]) -> dict[str, Any]:
    """Derive weekday, weekend and holiday factors from the weekly STL seasonal component."""
    decomposition = stl_decompose(daily_history, 7)
    level = mean(daily_history) if daily_history else 0.0
    seasonal = decomposition["seasonal"][:7]
    if level > 0:
        raw = [max(0.0, 1.0 + value / level) for value in seasonal]
    else:
        raw = [1.0] * 7
    weekday = mean(raw[:5])
    weekend = mean(raw[5:])
    weekly_mean = (5.0 * weekday + 2.0 * weekend) / 7.0
    if weekly_mean > 0:
        weekday /= weekly_mean
        weekend /= weekly_mean
    else:
        weekday = 1.0
        weekend = 1.0
    holiday = weekend * HOLIDAY_UPLIFT
    return {
        "weekday": round(weekday, 4),
        "weekend": round(weekend, 4),
        "holiday": round(holiday, 4),
        "daily_seasonal_index": [round(value, 4) for value in raw],
    }


def _derive_hour_shares(daily_history: list[float]) -> dict[int, float]:
    """Intraday share of daily orders per operating hour, smoothed by STL (trend + seasonal)."""
    hours = len(OPERATING_HOURS)
    total_weight = sum(HOUR_WEIGHTS[hour] for hour in OPERATING_HOURS)
    hourly: list[float] = []
    for day, day_total in enumerate(daily_history):
        for index, hour in enumerate(OPERATING_HOURS):
            share = HOUR_WEIGHTS[hour] / total_weight
            hourly.append(day_total * share * (1.0 + 0.05 * math.sin(1.3 * day + index)))
    decomposition = stl_decompose(hourly, hours)
    smoothed = [
        trend + seasonal
        for trend, seasonal in zip(decomposition["trend"], decomposition["seasonal"])
    ]
    days = len(daily_history)
    position_means = [
        max(0.0, mean(smoothed[day * hours + index] for day in range(days)))
        for index in range(hours)
    ]
    total = sum(position_means)
    if total <= 0:
        return {hour: 1.0 / hours for hour in OPERATING_HOURS}
    return {hour: position_means[index] / total for index, hour in enumerate(OPERATING_HOURS)}


def build_volume_curves(
    average_daily_orders: float,
    weekly_factors: dict[str, Any],
    hour_shares: dict[int, float],
) -> list[dict[str, Any]]:
    """Build VolumeCurve records (periodType, timeIndex, orderVolume) per period type and hour."""
    factors = {period: float(weekly_factors[period]) for period in PERIOD_TYPES}
    curves: list[dict[str, Any]] = []
    for period_type in PERIOD_TYPES:
        for hour in OPERATING_HOURS:
            volume = average_daily_orders * factors[period_type] * hour_shares[hour]
            curves.append(
                {
                    "period_type": period_type,
                    "time_index": hour,
                    "order_volume": round(volume, 4),
                }
            )
    return curves


def predict_daily_orders(project: "Project") -> dict[str, Any]:
    """Forecast average daily orders and order volume curves for a project."""
    subsidy_rate = float(project.platform_subsidy_rate)
    elasticity = float(project.price_elasticity_coefficient)
    category_factor = float(project.category_influence_factor)

    # Tier 1: exposure prediction from location factors.
    exposure_rate = estimate_exposure_rate(project)
    exposed_customers = max(project.daily_customers, 0.0) * exposure_rate

    # Tier 2: in-store conversion from category match and category influence.
    category_match = estimate_category_match(project)
    in_store_rate = _clamp(project.conversion_rate * category_match * category_factor, 0.0, 1.0)

    # Tier 3: order conversion from price sensitivity and platform subsidy elasticity.
    customer_unit_price = project.avg_item_price * (1.0 - subsidy_rate)
    subsidy_multiplier = calculate_subsidy_demand_multiplier(subsidy_rate, elasticity)
    if customer_unit_price > 0:
        price_factor = (REFERENCE_CUSTOMER_PRICE / customer_unit_price) ** PRICE_SENSITIVITY_EXPONENT
    else:
        price_factor = 1.0
    order_conversion_rate = _clamp(
        BASE_ORDER_CONVERSION_RATE * subsidy_multiplier * price_factor, 0.0, 1.0
    )

    average_daily_orders = exposed_customers * in_store_rate * order_conversion_rate

    daily_history = _synthetic_daily_history(average_daily_orders)
    weekly = _derive_weekly_factors(daily_history)
    hour_shares = _derive_hour_shares(daily_history)
    curves = build_volume_curves(average_daily_orders, weekly, hour_shares)

    return {
        "exposure_rate": round(exposure_rate, 4),
        "exposed_customers": round(exposed_customers, 4),
        "category_match_score": round(category_match, 4),
        "category_influence_factor": category_factor,
        "in_store_conversion_rate": round(in_store_rate, 4),
        "platform_subsidy_rate": subsidy_rate,
        "price_elasticity_coefficient": elasticity,
        "subsidy_demand_multiplier": round(subsidy_multiplier, 4),
        "customer_unit_price": round(customer_unit_price, 4),
        "order_conversion_rate": round(order_conversion_rate, 4),
        "average_daily_orders": round(average_daily_orders, 4),
        "predicted_daily_orders": round(average_daily_orders, 4),
        "weekly_factors": {
            "weekday": weekly["weekday"],
            "weekend": weekly["weekend"],
            "holiday": weekly["holiday"],
        },
        "daily_seasonal_index": weekly["daily_seasonal_index"],
        "volume_curves": curves,
    }
