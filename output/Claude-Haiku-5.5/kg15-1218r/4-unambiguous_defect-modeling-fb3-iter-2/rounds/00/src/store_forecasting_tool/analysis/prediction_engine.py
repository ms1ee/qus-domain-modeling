"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity with platform subsidy).
Hourly fluctuation curves for weekdays, weekends and holidays are derived with an
STL-style decomposition (trend + seasonal + residual, computed on the log scale).
"""
from __future__ import annotations

import math
from typing import Mapping

import numpy as np
import pandas as pd

from ..core.project_models import Project

LOCATION_FACTORS: dict[str, float] = {
    "transport hub": 1.30,
    "commercial": 1.20,
    "tourist": 1.25,
    "office": 1.10,
    "mixed": 1.05,
    "residential": 1.00,
    "campus": 0.95,
    "industrial": 0.80,
}
DEFAULT_LOCATION_FACTOR = 1.0
CATEGORY_MATCH_FLOOR = 0.6
BASE_ORDER_CONVERSION = 0.60
MAX_ORDER_CONVERSION = 0.95

WEEKEND_MULTIPLIER = 1.2
HOLIDAY_MULTIPLIER = 1.35
PERIOD_TYPES = ("weekday", "weekend", "holiday")
PERIOD_SHAPE_BOOST = {"weekday": 1.0, "weekend": 1.10, "holiday": 1.25}
PEAK_START_HOUR = 10
PEAK_END_HOUR = 22

HOURLY_PROFILE: tuple[float, ...] = (
    0.20, 0.10, 0.05, 0.03, 0.02, 0.05, 0.20, 0.50, 0.70, 0.90, 1.40, 1.90,
    2.20, 1.60, 1.10, 0.90, 0.90, 1.10, 1.70, 2.30, 2.40, 1.90, 1.20, 0.50,
)
SYNTHETIC_DAYS = 28
STL_PERIOD = 24


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(business_circle_type).strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def calculate_exposure(project: Project) -> float:
    """Daily exposed customers after applying the location factor."""
    return float(project.daily_customers) * get_location_factor(project.business_circle_type)


def calculate_category_match(categories: Mapping[str, float]) -> float:
    """Category match score in [CATEGORY_MATCH_FLOOR, 1] based on category balance.

    A balanced menu (normalised entropy close to 1) scores highest.
    """
    values = [max(float(v), 0.0) for v in categories.values()]
    count = len(values)
    total = sum(values)
    if count <= 1 or total <= 0:
        return CATEGORY_MATCH_FLOOR
    probabilities = [v / total for v in values if v > 0]
    entropy = -sum(p * math.log(p) for p in probabilities)
    balance = entropy / math.log(count)
    return CATEGORY_MATCH_FLOOR + (1.0 - CATEGORY_MATCH_FLOOR) * balance


def calculate_in_store_rate(conversion_rate: float, category_match: float) -> float:
    """In-store conversion rate adjusted by category match."""
    return min(max(float(conversion_rate) * category_match, 0.0), 1.0)


def calculate_order_rate(subsidy_rate: float, elasticity: float) -> float:
    """Order conversion rate under price sensitivity.

    A subsidy of s lowers the customer price by s; demand rises by
    elasticity * s (constant-elasticity model).
    """
    rate = BASE_ORDER_CONVERSION * (1.0 + float(elasticity) * float(subsidy_rate))
    return min(max(rate, 0.0), MAX_ORDER_CONVERSION)


def customer_unit_price(avg_item_price: float, subsidy_rate: float) -> float:
    """Customer unit price after the platform subsidy."""
    return float(avg_item_price) * (1.0 - float(subsidy_rate))


def stl_decompose(series: pd.Series, period: int) -> tuple[pd.Series, pd.Series, pd.Series]:
    """STL-style additive decomposition: returns (trend, seasonal, residual).

    The trend is a centred moving average over one full period; the seasonal
    component is the mean detrended value at each position in the cycle.
    """
    values = pd.Series(series, dtype=float).reset_index(drop=True)
    count = len(values)
    if count < 2 * period:
        raise ValueError("series must contain at least two full periods")

    trend = values.rolling(window=period, center=True).mean()
    if period % 2 == 0:
        trend = trend.rolling(window=2, center=True).mean()
    trend = trend.interpolate(limit_direction="both")

    detrended = values - trend
    positions = np.arange(count) % period
    pattern = detrended.groupby(positions).mean()
    pattern = pattern - pattern.mean()
    seasonal = pd.Series(pattern.reindex(positions).to_numpy(), index=values.index)
    residual = values - trend - seasonal
    return trend, seasonal, residual


def _day_hourly_profile(period_type: str) -> np.ndarray:
    base = np.array(HOURLY_PROFILE, dtype=float)
    boost = PERIOD_SHAPE_BOOST.get(period_type, 1.0)
    if boost == 1.0:
        return base
    hours = np.arange(24)
    peak_mask = (hours >= PEAK_START_HOUR) & (hours < PEAK_END_HOUR)
    return np.where(peak_mask, base * boost, base)


def hourly_shares(period_type: str) -> np.ndarray:
    """Share of a day's orders falling into each of the 24 hours (sums to 1)."""
    profile = _day_hourly_profile(period_type)
    hours = np.arange(SYNTHETIC_DAYS * 24)
    weekly_growth = 1.0 + 0.01 * (hours // (7 * 24))
    series = np.tile(profile, SYNTHETIC_DAYS) * weekly_growth
    _, seasonal, _ = stl_decompose(pd.Series(np.log(series)), STL_PERIOD)
    pattern = np.exp(seasonal.to_numpy()[:STL_PERIOD])
    return pattern / pattern.sum()


def build_fluctuation_curves(average_daily_orders: float) -> tuple[dict, dict]:
    """Build hourly order curves for weekday, weekend and holiday.

    Returns ``(curves, period_daily_orders)``. The weekly average of the daily
    totals equals ``average_daily_orders``.
    """
    weekday_base = average_daily_orders * 7.0 / (5.0 + 2.0 * WEEKEND_MULTIPLIER)
    period_daily = {
        "weekday": weekday_base,
        "weekend": weekday_base * WEEKEND_MULTIPLIER,
        "holiday": weekday_base * HOLIDAY_MULTIPLIER,
    }
    curves = {
        period: [round(float(period_daily[period] * share), 3) for share in hourly_shares(period)]
        for period in PERIOD_TYPES
    }
    rounded_daily = {period: round(float(value), 3) for period, value in period_daily.items()}
    return curves, rounded_daily


def predict_daily_orders(project: Project) -> dict:
    """Forecast daily orders and related forecasting results for a project."""
    subsidy = float(project.platform_subsidy_rate)
    elasticity = float(project.price_elasticity)
    category_factor = float(project.category_influence_factor)

    location_factor = get_location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * location_factor
    category_match = calculate_category_match(project.categories)
    in_store_rate = calculate_in_store_rate(project.conversion_rate, category_match)
    order_rate = calculate_order_rate(subsidy, elasticity)

    average_orders = exposure * in_store_rate * order_rate * category_factor
    unit_price = customer_unit_price(project.avg_item_price, subsidy)
    curves, period_daily = build_fluctuation_curves(average_orders)

    return {
        "average_daily_orders": float(average_orders),
        "exposure_customers": float(exposure),
        "location_factor": float(location_factor),
        "category_match_score": float(category_match),
        "in_store_conversion_rate": float(in_store_rate),
        "order_conversion_rate": float(order_rate),
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "category_influence_factor": category_factor,
        "customer_unit_price": float(unit_price),
        "conversion_stages": [
            {"stage_name": "exposure", "rate": float(location_factor)},
            {"stage_name": "in_store_conversion", "rate": float(in_store_rate)},
            {"stage_name": "order_conversion", "rate": float(order_rate)},
        ],
        "period_daily_orders": period_daily,
        "fluctuation_curves": curves,
    }
