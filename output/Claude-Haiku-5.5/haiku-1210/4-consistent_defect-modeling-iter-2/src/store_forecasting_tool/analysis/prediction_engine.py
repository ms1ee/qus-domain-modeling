"""Order volume forecasting engine.

Conversion chain:
    exposure rate (location factors)
      -> in-store conversion rate (category match)
      -> order conversion rate (price sensitivity with platform subsidy)

Time-period volume curves (weekday / weekend / holiday) are derived from a
seasonal-trend decomposition (STL-style, implemented with pandas).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List

import pandas as pd

from ..core.project_models import Project

BASE_EXPOSURE_RATE = 0.70
BASE_IN_STORE_CONVERSION = 0.50

LOCATION_FACTORS: Dict[str, float] = {
    "transport": 1.20,
    "subway": 1.20,
    "cbd": 1.15,
    "office": 1.15,
    "commercial": 1.10,
    "university": 1.05,
    "campus": 1.05,
    "scenic": 1.00,
    "tourist": 1.00,
    "community": 0.90,
    "residential": 0.85,
}
DEFAULT_LOCATION_FACTOR = 1.0

OFFICE_KEYWORDS = ("office", "cbd", "business")
WEEKLY_PATTERNS: Dict[str, List[float]] = {
    "office": [1.10, 1.10, 1.10, 1.10, 1.00, 0.65, 0.55],
    "default": [0.90, 0.90, 0.92, 0.95, 1.10, 1.30, 1.20],
}
HOLIDAY_UPLIFT = 1.25
HOLIDAY_BLOCK_DECAY = (1.00, 0.92, 0.85)
HISTORY_WEEKS = 8
HISTORY_START = "2024-01-01"  # a Monday
STL_PERIOD = 7
WEEKDAY_COUNT = 5
DAYS_IN_WEEK = 7
DECOMPOSITION_NAME = "STL-style seasonal-trend decomposition (period=7, centred moving-average trend)"


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    text = (business_circle_type or "").lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_diversity(categories: Dict[str, float]) -> float:
    """Normalised Shannon entropy of the category mix (0 = single category, 1 = even mix)."""
    positives = [value for value in categories.values() if value > 0]
    if len(positives) <= 1:
        return 0.0
    total = sum(positives)
    entropy = -sum((p / total) * math.log(p / total) for p in positives)
    return clamp(entropy / math.log(len(positives)))


def compute_exposure_rate(project: Project) -> float:
    return clamp(BASE_EXPOSURE_RATE * location_factor(project.business_circle_type))


def compute_category_match(project: Project) -> float:
    diversity = category_diversity(project.categories)
    return max(project.category_influence_factor, 0.0) * (0.7 + 0.6 * diversity)


def compute_in_store_conversion(project: Project) -> float:
    return clamp(BASE_IN_STORE_CONVERSION * compute_category_match(project))


def compute_order_conversion(project: Project) -> float:
    """Price-elasticity lift: customers paying (1 - subsidy) * price order more often."""
    subsidy = clamp(project.subsidy_rate, 0.0, 0.95)
    elasticity = max(project.price_elasticity, 0.0)
    lift = (1.0 - subsidy) ** (-elasticity)
    return clamp(project.conversion_rate * lift)


def seasonal_trend_decompose(
    series: pd.Series, period: int = STL_PERIOD, iterations: int = 2
) -> pd.DataFrame:
    """Multiplicative STL-style decomposition of a daily series.

    Trend: centred moving average over one period. Seasonal: mean detrended ratio
    per day-of-week, normalised to mean 1. Iterated to refine the components.
    """
    if not isinstance(series.index, pd.DatetimeIndex):
        raise TypeError("seasonal_trend_decompose requires a DatetimeIndex")
    observed = series.astype(float)
    positions = pd.Series(
        [int(day) % period for day in observed.index.dayofweek], index=observed.index
    )
    seasonal = pd.Series(1.0, index=observed.index)
    trend = observed.copy()
    for _ in range(iterations):
        deseasonalised = observed / seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        detrended = observed / trend
        cycle_means = detrended.groupby(positions).mean()
        cycle_means = cycle_means / cycle_means.mean()
        seasonal = positions.map(cycle_means).astype(float)
    remainder = observed / (trend * seasonal)
    return pd.DataFrame(
        {"observed": observed, "trend": trend, "seasonal": seasonal, "remainder": remainder}
    )


def build_history(base_orders: float, pattern: List[float]) -> pd.Series:
    """Synthetic daily order history: base level x weekly pattern x slow cycle."""
    index = pd.date_range(HISTORY_START, periods=HISTORY_WEEKS * DAYS_IN_WEEK, freq="D")
    values = [
        base_orders * pattern[ts.dayofweek] * (1.0 + 0.03 * math.sin(2.0 * math.pi * i / 28.0))
        for i, ts in enumerate(index)
    ]
    return pd.Series(values, index=index, name="orders")


def _zero_curves() -> Dict[str, Any]:
    return {
        "weekday": [0.0] * WEEKDAY_COUNT,
        "weekend": [0.0] * (DAYS_IN_WEEK - WEEKDAY_COUNT),
        "holiday": [0.0] * len(HOLIDAY_BLOCK_DECAY),
        "seasonal_indices": [0.0] * DAYS_IN_WEEK,
        "trend_level": 0.0,
        "decomposition_algorithm": DECOMPOSITION_NAME,
    }


def build_volume_curves(base_orders: float, business_circle_type: str) -> Dict[str, Any]:
    """Order volume fluctuation curves for weekday, weekend and holiday periods."""
    if base_orders <= 0:
        return _zero_curves()

    text = (business_circle_type or "").lower()
    pattern_key = "office" if any(k in text for k in OFFICE_KEYWORDS) else "default"
    history = build_history(base_orders, WEEKLY_PATTERNS[pattern_key])
    decomposition = seasonal_trend_decompose(history)

    weekly = decomposition["seasonal"].groupby(history.index.dayofweek).mean()
    seasonal_indices = [float(weekly.loc[day]) for day in range(DAYS_IN_WEEK)]

    weekday_curve = [base_orders * seasonal_indices[d] for d in range(WEEKDAY_COUNT)]
    weekend_days = range(WEEKDAY_COUNT, DAYS_IN_WEEK)
    weekend_curve = [base_orders * seasonal_indices[d] for d in weekend_days]
    weekend_level = sum(seasonal_indices[d] for d in weekend_days) / len(weekend_days)
    holiday_curve = [
        base_orders * weekend_level * HOLIDAY_UPLIFT * decay for decay in HOLIDAY_BLOCK_DECAY
    ]
    return {
        "weekday": weekday_curve,
        "weekend": weekend_curve,
        "holiday": holiday_curve,
        "seasonal_indices": seasonal_indices,
        "trend_level": float(decomposition["trend"].mean()),
        "decomposition_algorithm": DECOMPOSITION_NAME,
    }


def _mean(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Run the two-tier conversion chain and the time-period volume model."""
    exposure_rate = compute_exposure_rate(project)
    exposed_customers = max(project.daily_customers, 0.0) * exposure_rate

    in_store_rate = compute_in_store_conversion(project)
    visitors = exposed_customers * in_store_rate

    order_rate = compute_order_conversion(project)
    base_daily_orders = visitors * order_rate

    curves = build_volume_curves(base_daily_orders, project.business_circle_type)
    period_averages = {
        "weekday": _mean(curves["weekday"]),
        "weekend": _mean(curves["weekend"]),
        "holiday": _mean(curves["holiday"]),
    }
    weekly_average = (
        WEEKDAY_COUNT * period_averages["weekday"]
        + (DAYS_IN_WEEK - WEEKDAY_COUNT) * period_averages["weekend"]
    ) / DAYS_IN_WEEK

    subsidy = clamp(project.subsidy_rate, 0.0, 0.95)
    return {
        "location_factor": location_factor(project.business_circle_type),
        "exposure_rate": exposure_rate,
        "exposed_customers": exposed_customers,
        "in_store_conversion_rate": in_store_rate,
        "category_match": compute_category_match(project),
        "visitors": visitors,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy,
        "price_elasticity": project.price_elasticity,
        "category_influence_factor": project.category_influence_factor,
        "customer_unit_price": project.avg_item_price * (1.0 - subsidy),
        "base_daily_orders": base_daily_orders,
        "predicted_daily_orders": weekly_average,
        "time_period_averages": period_averages,
        "volume_curves": curves,
    }
