"""Three-tier order volume forecasting with an STL-style time-series decomposition.

Chain:
    exposure = daily_customers * location factor
    in-store conversion = conversion_rate * category factor
    order conversion = base order conversion * price-elasticity demand uplift
    predicted daily orders = exposure * in-store conversion * order conversion
"""

from __future__ import annotations

import math
import random
from typing import Any

import pandas as pd

from ..core.project_models import (
    BASE_ORDER_CONVERSION,
    BUSINESS_CIRCLE_FACTORS,
    DAYS_PER_MONTH,
    Project,
    clamp,
    get_category_profile,
    normalize_categories,
)

HISTORY_DAYS = 364
HISTORY_START = "2024-01-01"  # a Monday, so position mod 7 equals day of week
HISTORY_SEED = 20240101
STL_PERIOD = 7
WEEKDAY_PROFILE = (0.90, 0.90, 0.92, 0.95, 1.05, 1.20, 1.15)  # Mon..Sun
SEASONAL_AMPLITUDE = 0.08
HOLIDAY_UPLIFT = 1.35
NOISE_STD = 0.03
HOLIDAY_DATES = frozenset({"01-01", "05-01", "10-01", "12-25"})


def is_holiday(ts: pd.Timestamp) -> bool:
    """Return True if the date is in the configured holiday calendar."""
    return f"{ts.month:02d}-{ts.day:02d}" in HOLIDAY_DATES


def category_match_factor(categories: dict[str, float]) -> float:
    """Weighted category match score (around 1.0) from normalized category shares."""
    shares = normalize_categories(categories)
    if not shares:
        return 1.0
    return sum(share * get_category_profile(name)[1] for name, share in shares.items())


def simulate_order_history(base_orders: float, days: int = HISTORY_DAYS,
                           seed: int = HISTORY_SEED) -> pd.Series:
    """Generate a deterministic synthetic daily order history around the base level."""
    rng = random.Random(seed)
    index = pd.date_range(HISTORY_START, periods=days, freq="D")
    values = []
    for ts in index:
        weekday = WEEKDAY_PROFILE[ts.dayofweek]
        seasonal = 1.0 + SEASONAL_AMPLITUDE * math.sin(2.0 * math.pi * ts.dayofyear / 365.0)
        holiday = HOLIDAY_UPLIFT if is_holiday(ts) else 1.0
        noise = max(0.5, 1.0 + rng.gauss(0.0, NOISE_STD))
        values.append(base_orders * weekday * seasonal * holiday * noise)
    return pd.Series(values, index=index, name="orders")


def stl_decompose(series: pd.Series, period: int = STL_PERIOD,
                  inner_iterations: int = 3) -> pd.DataFrame:
    """Simplified STL decomposition: observed = trend + seasonal + residual.

    Trend is a centered moving average; the seasonal component is the mean of each
    cycle position of the detrended series, iteratively refined.
    """
    values = series.astype(float)
    positions = pd.Series([i % period for i in range(len(values))], index=values.index)
    trend = values.rolling(window=period, center=True, min_periods=1).mean()
    seasonal = pd.Series(0.0, index=values.index)
    for _ in range(inner_iterations):
        detrended = values - trend
        cycle_means = detrended.groupby(positions).mean()
        cycle_means = cycle_means - cycle_means.mean()
        seasonal = positions.map(cycle_means).astype(float)
        deseasonalized = values - seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
    residual = values - trend - seasonal
    return pd.DataFrame(
        {"observed": values, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def build_time_curves(base_orders: float) -> dict[str, Any]:
    """Build weekday / weekend / holiday order multipliers from the decomposed history."""
    history = simulate_order_history(base_orders)
    overall = float(history.mean())
    if overall <= 0:
        return {"weekday": 1.0, "weekend": 1.0, "holiday": 1.0,
                "weekly_seasonal_index": [1.0] * 7}

    dow = pd.Series([ts.dayofweek for ts in history.index], index=history.index)
    hol = pd.Series([is_holiday(ts) for ts in history.index], index=history.index)
    weekday_vals = history[(dow < 5) & (~hol)]
    weekend_vals = history[(dow >= 5) & (~hol)]
    holiday_vals = history[hol]

    def _factor(values: pd.Series) -> float:
        return float(values.mean()) / overall if len(values) else 1.0

    decomposition = stl_decompose(history)
    seasonal_by_dow = decomposition["seasonal"].groupby(dow).mean()
    weekly_index = [round(1.0 + float(seasonal_by_dow.get(d, 0.0)) / overall, 4)
                    for d in range(7)]
    return {
        "weekday": _factor(weekday_vals),
        "weekend": _factor(weekend_vals),
        "holiday": _factor(holiday_vals),
        "weekly_seasonal_index": weekly_index,
    }


def predict_daily_orders(project: Project) -> dict[str, Any]:
    """Forecast average daily orders through the three-tier conversion chain."""
    circle = str(project.business_circle_type).strip().lower()
    location_factor = BUSINESS_CIRCLE_FACTORS.get(circle, 1.0)
    exposure = project.daily_customers * location_factor

    category_match = category_match_factor(project.categories)
    category_factor = category_match * project.category_influence
    in_store_conversion = clamp(project.conversion_rate * category_factor, 0.0, 1.0)

    subsidy_rate = project.platform_subsidy_rate
    # Subsidy lowers the customer price by subsidy_rate; with elasticity e,
    # demand changes by e * subsidy_rate (price drop -> demand rise).
    demand_uplift = 1.0 + project.price_elasticity * subsidy_rate
    order_conversion = clamp(BASE_ORDER_CONVERSION * demand_uplift, 0.0, 1.0)
    customer_unit_price = project.avg_item_price * (1.0 - subsidy_rate)

    base_orders = exposure * in_store_conversion * order_conversion
    curves = build_time_curves(base_orders)

    return {
        "exposure": exposure,
        "location_factor": location_factor,
        "business_circle_type": project.business_circle_type,
        "category_match_factor": category_match,
        "category_influence": project.category_influence,
        "category_factor": category_factor,
        "in_store_conversion": in_store_conversion,
        "order_conversion": order_conversion,
        "platform_subsidy_rate": subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "demand_uplift": demand_uplift,
        "customer_unit_price": customer_unit_price,
        "predicted_daily_orders": base_orders,
        "monthly_orders": base_orders * DAYS_PER_MONTH,
        "weekday_orders": base_orders * curves["weekday"],
        "weekend_orders": base_orders * curves["weekend"],
        "holiday_orders": base_orders * curves["holiday"],
        "time_curve_factors": {
            "weekday": curves["weekday"],
            "weekend": curves["weekend"],
            "holiday": curves["holiday"],
        },
        "weekly_seasonal_index": curves["weekly_seasonal_index"],
    }
