"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity to platform subsidy).
Fluctuation curves for weekdays, weekends and holidays are derived from a
simplified STL-style decomposition (trend + weekly seasonality + residual).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Tuple

import pandas as pd

from ..core.project_models import (
    BUSINESS_CIRCLE_LOCATION_FACTORS,
    DEFAULT_FORECAST_SETTINGS,
    Project,
)

DEFAULT_PLATFORM_SUBSIDY_RATE = DEFAULT_FORECAST_SETTINGS["platform_subsidy_rate"]
DEFAULT_PRICE_ELASTICITY = DEFAULT_FORECAST_SETTINGS["price_elasticity_coefficient"]
DEFAULT_CATEGORY_INFLUENCE = DEFAULT_FORECAST_SETTINGS["category_influence_factor"]

BASE_ORDER_CONVERSION = 0.6
CATEGORY_MATCH_MIN = 0.85
CATEGORY_MATCH_SPAN = 0.30

# Relative share of each hour (0-23) in a day's orders.
HOURLY_PROFILE: Tuple[float, ...] = (
    0.2, 0.1, 0.05, 0.05, 0.05, 0.1,
    0.3, 0.6, 0.8, 0.7, 0.9, 1.8,
    2.6, 1.6, 0.9, 0.7, 0.8, 1.2,
    2.2, 2.5, 1.8, 1.2, 0.8, 0.4,
)
PERIOD_TYPES: Tuple[str, ...] = ("weekday", "weekend", "holiday")
PERIOD_MULTIPLIERS: Dict[str, float] = {"weekday": 1.0, "weekend": 1.2, "holiday": 1.4}
HOLIDAY_DAY_INDEXES = frozenset({2, 3, 4})
STL_HORIZON_DAYS = 28
WEEKLY_GROWTH_RATE = 0.002
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier for a business district type (1.0 when unknown)."""
    text = str(business_circle_type or "").strip()
    if text in BUSINESS_CIRCLE_LOCATION_FACTORS:
        return BUSINESS_CIRCLE_LOCATION_FACTORS[text]
    return BUSINESS_CIRCLE_LOCATION_FACTORS.get(text.lower(), 1.0)


def compute_exposure(project: Project) -> float:
    """Stage 1: potential customers exposed to the store per day."""
    return max(0.0, float(project.daily_customers)) * get_location_factor(project.business_circle_type)


def compute_category_match(categories: Mapping[str, float]) -> float:
    """Category match multiplier in [0.85, 1.15] based on normalised category diversity."""
    values = [max(0.0, float(v)) for v in categories.values()]
    total = sum(values)
    if not values or total <= 0:
        return 1.0
    if len(values) == 1:
        diversity = 0.0
    else:
        probabilities = [v / total for v in values if v > 0]
        entropy = -sum(p * math.log(p) for p in probabilities)
        diversity = entropy / math.log(len(values))
    return CATEGORY_MATCH_MIN + CATEGORY_MATCH_SPAN * diversity


def compute_in_store_conversion(project: Project, category_match: float) -> float:
    """Stage 2: share of exposed customers entering the store."""
    return _clamp(float(project.conversion_rate) * category_match, 0.0, 1.0)


def compute_order_conversion(subsidy_rate: float, elasticity: float) -> float:
    """Stage 3: share of store visitors placing an order.

    A platform subsidy lowers the customer unit price by ``subsidy_rate``; with
    price elasticity ``e`` demand rises by ``e * subsidy_rate``.
    """
    return _clamp(BASE_ORDER_CONVERSION * (1.0 + elasticity * subsidy_rate), 0.0, 1.0)


def compute_customer_unit_price(avg_item_price: float, subsidy_rate: float) -> float:
    """Customer unit price after the platform subsidy."""
    return max(0.0, float(avg_item_price) * (1.0 - subsidy_rate))


def stl_decompose(values: List[float], period: int = 7) -> Tuple[List[float], List[float], List[float]]:
    """Simplified STL-style decomposition (moving-average trend, periodic seasonal).

    Returns (trend, seasonal, residual) lists with the same length as ``values``.
    """
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n == 0:
        return [], [], []
    period = max(1, int(period))
    if period % 2 == 0:
        trend = series.rolling(period, center=True, min_periods=1).mean()
        trend = trend.rolling(2, center=True, min_periods=1).mean()
    else:
        trend = series.rolling(period, center=True, min_periods=1).mean()
    trend = trend.bfill().ffill()
    detrended = series - trend
    positions = [i % period for i in range(n)]
    cycle = detrended.groupby(positions).mean()
    cycle = cycle - cycle.mean()
    seasonal = pd.Series([float(cycle.loc[p]) for p in positions], dtype=float)
    residual = series - trend - seasonal
    return (
        [float(x) for x in trend],
        [float(x) for x in seasonal],
        [float(x) for x in residual],
    )


def _day_type(day_index: int) -> str:
    if day_index in HOLIDAY_DAY_INDEXES:
        return "holiday"
    if day_index % 7 in (5, 6):
        return "weekend"
    return "weekday"


def build_fluctuation_curves(daily_orders: float) -> Tuple[List[Dict[str, Any]], Dict[str, List[float]]]:
    """Build hourly order fluctuation curves for weekday, weekend and holiday.

    The average daily orders are kept consistent with the weekly mean.
    Returns (curves, stl_components).
    """
    base = max(0.0, float(daily_orders))
    weekly_mean = (5 * PERIOD_MULTIPLIERS["weekday"] + 2 * PERIOD_MULTIPLIERS["weekend"]) / 7.0
    norm = 1.0 / weekly_mean

    series = []
    for day in range(STL_HORIZON_DAYS):
        ptype = _day_type(day)
        growth = 1.0 + WEEKLY_GROWTH_RATE * (day // 7)
        series.append(base * norm * PERIOD_MULTIPLIERS[ptype] * growth)

    trend, seasonal, residual = stl_decompose(series, period=7)
    mean_series = sum(series) / len(series) if series else 0.0
    first_trend, last_trend = trend[0], trend[-1]
    change = (last_trend - first_trend) / first_trend * 100.0 if first_trend > 0 else 0.0
    if change > 1.0:
        direction = "upward"
    elif change < -1.0:
        direction = "downward"
    else:
        direction = "flat"
    trend_text = f"{direction} ({change:+.1f}% over {STL_HORIZON_DAYS} days)"

    weekly_seasonal = seasonal[:7]
    amplitude = (
        (max(weekly_seasonal) - min(weekly_seasonal)) / mean_series * 100.0
        if mean_series > 0 and weekly_seasonal
        else 0.0
    )
    peak = max(range(len(weekly_seasonal)), key=lambda i: weekly_seasonal[i]) if weekly_seasonal else 0
    seasonal_text = f"weekly swing {amplitude:.1f}% of mean, peak on {DAY_NAMES[peak]}"

    weight_sum = sum(HOURLY_PROFILE)
    curves: List[Dict[str, Any]] = []
    for ptype in PERIOD_TYPES:
        day_total = base * norm * PERIOD_MULTIPLIERS[ptype]
        values = [round(day_total * w / weight_sum, 2) for w in HOURLY_PROFILE]
        curves.append(
            {
                "period_type": ptype,
                "trend_component": trend_text,
                "seasonal_component": seasonal_text,
                "values": values,
            }
        )

    stl_components = {
        "trend": [round(x, 2) for x in trend],
        "seasonal": [round(x, 2) for x in seasonal],
        "residual": [round(x, 2) for x in residual],
    }
    return curves, stl_components


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and customer unit price for a project.

    Forecast parameters (platform subsidy rate, price elasticity coefficient,
    category influence factor) are read from ``project.forecast_settings``.
    """
    settings = getattr(project, "forecast_settings", None) or {}
    subsidy = float(settings.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE))
    elasticity = float(settings.get("price_elasticity_coefficient", DEFAULT_PRICE_ELASTICITY))
    category_influence = float(settings.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE))

    location_factor = get_location_factor(project.business_circle_type)
    exposure = compute_exposure(project)
    category_match = compute_category_match(project.categories)
    in_store_rate = compute_in_store_conversion(project, category_match)
    order_rate = compute_order_conversion(subsidy, elasticity)
    raw_orders = max(0.0, exposure * in_store_rate * order_rate * category_influence)
    unit_price = compute_customer_unit_price(project.avg_item_price, subsidy)

    curves, stl_components = build_fluctuation_curves(raw_orders)

    return {
        "exposure": round(exposure, 2),
        "location_factor": location_factor,
        "category_match": round(category_match, 4),
        "in_store_conversion_rate": round(in_store_rate, 4),
        "order_conversion_rate": round(order_rate, 4),
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "category_influence_factor": category_influence,
        "avg_item_price": round(float(project.avg_item_price), 2),
        "customer_unit_price": round(unit_price, 2),
        "daily_orders": raw_orders,
        "predicted_daily_orders": round(raw_orders, 2),
        "fluctuation_curves": curves,
        "stl_components": stl_components,
    }
