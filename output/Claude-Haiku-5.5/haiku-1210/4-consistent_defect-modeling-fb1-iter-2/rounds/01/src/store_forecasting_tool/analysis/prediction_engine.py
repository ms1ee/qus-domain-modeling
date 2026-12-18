"""Order volume forecasting: exposure -> in-store conversion -> order conversion,
plus STL-based fluctuation curves for weekday, weekend and holiday periods."""
from __future__ import annotations

from typing import Any, Dict, Mapping

import numpy as np
import pandas as pd

from ..core.project_models import Project

LOCATION_FACTORS: Dict[str, float] = {
    "core business district": 1.20,
    "transport hub": 1.15,
    "commercial street": 1.10,
    "office area": 1.10,
    "university area": 1.05,
    "tourist area": 1.05,
    "residential area": 1.00,
    "community": 0.95,
}
DEFAULT_LOCATION_FACTOR = 1.0
BASE_ORDER_CONVERSION = 0.8
WEEK_PATTERN = (0.90, 0.85, 0.90, 0.95, 1.10, 1.25, 1.15)  # Monday .. Sunday
HOLIDAY_UPLIFT = 1.30
STL_PERIOD = 7
ANALYSIS_WEEKS = 4
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on business district type."""
    key = str(business_circle_type or "").strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def category_match_factor(categories: Mapping[str, float], influence_factor: float) -> float:
    """In-store conversion multiplier from category structure.

    A more diversified category mix gives a slightly higher match; the
    user-adjustable category influence factor scales the result.
    """
    if not categories:
        return float(influence_factor)
    total = sum(max(float(v), 0.0) for v in categories.values())
    if total <= 0:
        return float(influence_factor)
    shares = [max(float(v), 0.0) / total for v in categories.values()]
    diversity = 1.0 - sum(s * s for s in shares)
    return (0.9 + 0.2 * diversity) * float(influence_factor)


def price_demand_uplift(subsidy_rate: float, elasticity: float) -> float:
    """Demand uplift from a platform subsidy, using a constant price elasticity model.

    The subsidy lowers the customer unit price by subsidy_rate; with elasticity e,
    the quantity change is e * subsidy_rate.
    """
    return 1.0 + float(elasticity) * float(subsidy_rate)


def stl_decompose(
    values: Any,
    period: int = STL_PERIOD,
    seasonal_window: int = 7,
    trend_window: int = None,
    inner_iterations: int = 2,
) -> Dict[str, np.ndarray]:
    """Simplified STL decomposition (seasonal-trend decomposition using loess-like smoothing).

    Implements the inner loop of STL: cycle-subseries smoothing, low-pass filtering
    to separate the seasonal part, and moving-average trend estimation.
    """
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n < 2 * period:
        raise ValueError("STL decomposition requires at least two full periods of data")
    if trend_window is None:
        trend_window = 2 * period + 1

    trend = np.zeros(n)
    seasonal = np.zeros(n)
    for _ in range(inner_iterations):
        detrended = y - trend
        cycle = np.zeros(n)
        for k in range(period):
            subseries = pd.Series(detrended[k::period])
            smoothed = subseries.rolling(seasonal_window, center=True, min_periods=1).mean()
            cycle[k::period] = smoothed.to_numpy()
        low = (
            pd.Series(cycle)
            .rolling(period, center=True, min_periods=1)
            .mean()
            .rolling(period, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        seasonal = cycle - low
        deseasonalized = y - seasonal
        trend = (
            pd.Series(deseasonalized)
            .rolling(trend_window, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
    residual = y - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def build_order_volume_curves(base_orders: float) -> Dict[str, Dict[str, Any]]:
    """Generate weekday / weekend / holiday fluctuation curves via STL."""
    base = max(float(base_orders), 0.0)
    days = STL_PERIOD * ANALYSIS_WEEKS
    series = np.array([base * WEEK_PATTERN[i % STL_PERIOD] for i in range(days)])
    parts = stl_decompose(series, period=STL_PERIOD)
    seasonal = parts["seasonal"]
    trend_level = float(np.mean(parts["trend"]))
    profile = [float(np.mean(seasonal[d::STL_PERIOD])) for d in range(STL_PERIOD)]
    daily = [max(trend_level + profile[d], 0.0) for d in range(STL_PERIOD)]

    weekday_values = daily[0:5]
    weekend_values = daily[5:7]
    holiday_values = [v * HOLIDAY_UPLIFT for v in weekend_values]

    def _curve(values: list) -> Dict[str, Any]:
        return {
            "average_daily_orders": float(np.mean(values)),
            "fluctuation_values": [float(v) for v in values],
        }

    return {
        "weekday": _curve(weekday_values),
        "weekend": _curve(weekend_values),
        "holiday": _curve(holiday_values),
    }


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and related conversion results for a project."""
    loc_factor = location_factor(project.business_circle_type)
    exposure = max(float(project.daily_customers), 0.0) * loc_factor

    match_factor = category_match_factor(project.categories, project.category_influence_factor)
    instore_rate = min(max(float(project.conversion_rate) * match_factor, 0.0), 1.0)

    subsidy = float(project.platform_subsidy_rate)
    elasticity = float(project.price_elasticity_coefficient)
    uplift = price_demand_uplift(subsidy, elasticity)
    order_rate = min(max(BASE_ORDER_CONVERSION * uplift, 0.0), 1.0)

    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)
    predicted_orders = exposure * instore_rate * order_rate
    curves = build_order_volume_curves(predicted_orders)

    return {
        "predicted_daily_orders": float(predicted_orders),
        "exposure_customers": float(exposure),
        "location_factor": float(loc_factor),
        "category_match_factor": float(match_factor),
        "instore_conversion_rate": float(instore_rate),
        "order_conversion_rate": float(order_rate),
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "demand_uplift_from_subsidy": float(uplift),
        "customer_unit_price": float(customer_unit_price),
        "order_volume_curves": curves,
    }
