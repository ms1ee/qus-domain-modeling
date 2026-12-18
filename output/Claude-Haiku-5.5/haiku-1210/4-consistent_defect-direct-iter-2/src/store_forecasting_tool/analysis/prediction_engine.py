"""Order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).
"""
from __future__ import annotations

import random
from typing import Dict, List, Tuple

import pandas as pd

from ..core.project_models import Project

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

BASE_IN_STORE_RATE = 0.40
MAX_IN_STORE_RATE = 0.95
MAX_ORDER_RATE = 1.0
HOLIDAY_MULTIPLIER = 1.35
WEEKDAY_PATTERN = (0.92, 0.90, 0.94, 0.98, 1.12, 1.28, 1.26)
DAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
HISTORY_WEEKS = 12
RANDOM_SEED = 2024
STL_PERIOD = 7

LOCATION_FACTORS: Tuple[Tuple[str, float], ...] = (
    ("core commercial", 1.30),
    ("commercial", 1.25),
    ("transport hub", 1.25),
    ("office", 1.20),
    ("tourist", 1.15),
    ("university", 1.10),
    ("community", 1.00),
    ("residential", 1.00),
    ("suburban", 0.90),
)
CATEGORY_DEMAND_INDEX: Tuple[Tuple[str, float], ...] = (
    ("combo", 1.12),
    ("set", 1.12),
    ("drink", 1.10),
    ("beverage", 1.10),
    ("dessert", 1.08),
    ("main", 1.05),
    ("meal", 1.05),
    ("noodle", 1.02),
    ("staple", 1.00),
    ("rice", 1.00),
    ("snack", 0.98),
    ("side", 0.95),
)


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = (business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_FACTORS:
        if keyword in text:
            return factor
    return 1.0


def category_demand_index(category_name: str) -> float:
    """Demand index of a category, default 1.0 for unknown names."""
    text = category_name.lower()
    for keyword, index in CATEGORY_DEMAND_INDEX:
        if keyword in text:
            return index
    return 1.0


def category_match_index(categories: Dict[str, float]) -> float:
    """Proportion-weighted category demand index (1.0 when no composition is given)."""
    positive = {name: ratio for name, ratio in categories.items() if ratio > 0}
    total = sum(positive.values())
    if total <= 0:
        return 1.0
    return sum(ratio * category_demand_index(name) for name, ratio in positive.items()) / total


def stl_decompose(series: pd.Series, period: int = STL_PERIOD) -> pd.DataFrame:
    """Simplified STL-style decomposition into trend, seasonal and residual components.

    Trend: centered moving average over one full period.
    Seasonal: mean detrended ratio per position in the period, normalized to mean 1.
    Residual: observation minus trend and seasonal effect.
    """
    if period != STL_PERIOD:
        raise ValueError("Only weekly (period=7) decomposition is supported.")
    trend = series.rolling(window=period, center=True, min_periods=period).mean()
    trend = trend.bfill().ffill()
    safe_trend = trend.where(trend.abs() > 1e-12, other=float("nan"))
    detrended = (series / safe_trend).fillna(1.0)
    weekday_index = series.index.dayofweek
    raw = detrended.groupby(weekday_index).mean().reindex(range(period)).fillna(1.0)
    mean_raw = float(raw.mean())
    if mean_raw > 0:
        raw = raw / mean_raw
    seasonal = pd.Series([float(raw.loc[d]) for d in weekday_index], index=series.index)
    residual = series - trend * seasonal
    return pd.DataFrame({"trend": trend, "seasonal": seasonal, "residual": residual})


def _synthetic_history(base_orders: float, weeks: int = HISTORY_WEEKS, seed: int = RANDOM_SEED) -> pd.Series:
    rng = random.Random(seed)
    index = pd.date_range("2024-01-01", periods=weeks * 7, freq="D")
    values = [
        base_orders * WEEKDAY_PATTERN[day.dayofweek] * (1.0 + rng.uniform(-0.05, 0.05))
        for day in index
    ]
    return pd.Series(values, index=index, dtype=float)


def _fluctuation_curves(base_orders: float) -> Tuple[Dict[str, float], Dict[str, float]]:
    """Return (period daily orders, day-of-week daily orders) from STL seasonal indices."""
    if base_orders <= 0:
        return {"weekday": 0.0, "weekend": 0.0, "holiday": 0.0}, {label: 0.0 for label in DAY_LABELS}
    history = _synthetic_history(base_orders)
    decomposition = stl_decompose(history, period=STL_PERIOD)
    seasonal = decomposition.groupby(decomposition.index.dayofweek)["seasonal"].mean()
    day_orders = {DAY_LABELS[d]: base_orders * float(seasonal.loc[d]) for d in range(7)}
    weekday_index = sum(float(seasonal.loc[d]) for d in range(5)) / 5.0
    weekend_index = (float(seasonal.loc[5]) + float(seasonal.loc[6])) / 2.0
    period_orders = {
        "weekday": base_orders * weekday_index,
        "weekend": base_orders * weekend_index,
        "holiday": base_orders * HOLIDAY_MULTIPLIER,
    }
    return period_orders, day_orders


def predict_daily_orders(
    project: Project,
    *,
    subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> dict:
    """Predict average daily orders and related demand indicators."""
    location = location_factor(project.business_circle_type)
    exposure = max(project.daily_customers, 0.0) * location

    category_index = category_match_index(project.categories)
    in_store_rate = min(BASE_IN_STORE_RATE * category_index * category_influence, MAX_IN_STORE_RATE)
    in_store_rate = max(in_store_rate, 0.0)
    in_store_visits = exposure * in_store_rate

    order_rate = project.conversion_rate * (1.0 + price_elasticity * subsidy_rate)
    order_rate = min(max(order_rate, 0.0), MAX_ORDER_RATE)

    predicted_daily_orders = in_store_visits * order_rate
    customer_unit_price = project.avg_item_price * (1.0 - subsidy_rate)
    period_orders, day_orders = _fluctuation_curves(predicted_daily_orders)

    return {
        "exposure": exposure,
        "location_factor": location,
        "category_match_index": category_index,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visits": in_store_visits,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": price_elasticity,
        "category_influence": category_influence,
        "customer_unit_price": customer_unit_price,
        "predicted_daily_orders": predicted_daily_orders,
        "period_daily_orders": period_orders,
        "day_of_week_orders": day_orders,
    }
