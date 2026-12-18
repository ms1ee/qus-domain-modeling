"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure prediction (location factors)
    -> in-store conversion (category match)
    -> order conversion (price sensitivity to platform subsidy)

Daily order fluctuation curves are produced with a simplified STL
(seasonal-trend decomposition using loess-style moving averages) applied to a
simulated daily series spanning weekdays, weekends and holidays.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Dict, Iterable, List, Mapping, Set

import pandas as pd

from ..core.constants import (
    BASE_ORDER_CONVERSION,
    DAY_OF_WEEK_FACTORS,
    DEFAULT_EXPOSURE_FACTOR,
    HOLIDAY_MULTIPLIER,
    HOLIDAY_RANGES,
    IDEAL_CATEGORY_MIX,
    LOCATION_EXPOSURE_FACTORS,
    SIMULATION_DAYS,
    SIMULATION_START,
    WEEKDAY_NAMES,
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = (business_circle_type or "").strip().lower()
    return LOCATION_EXPOSURE_FACTORS.get(key, DEFAULT_EXPOSURE_FACTOR)


def normalize_category_mix(categories: Mapping[str, float]) -> Dict[str, float]:
    """Normalise category ratios so that they sum to one."""
    cleaned = {}
    for name, value in categories.items():
        value = float(value)
        if value > 0:
            cleaned[str(name).strip().lower()] = value
    total = sum(cleaned.values())
    if total <= 0:
        return {}
    return {name: value / total for name, value in cleaned.items()}


def category_match_score(categories: Mapping[str, float]) -> float:
    """Score in [0, 1] describing how close the category mix is to the benchmark."""
    mix = normalize_category_mix(categories)
    if not mix:
        return 0.5
    keys = set(IDEAL_CATEGORY_MIX) | set(mix)
    distance = sum(abs(mix.get(k, 0.0) - IDEAL_CATEGORY_MIX.get(k, 0.0)) for k in keys)
    return _clamp(1.0 - 0.5 * distance, 0.0, 1.0)


def stl_decompose(values: Iterable[float], period: int = 7, iterations: int = 2) -> pd.DataFrame:
    """Simplified STL decomposition.

    Returns a DataFrame with columns ``observed``, ``trend``, ``seasonal`` and
    ``residual``. The trend is extracted with two centred moving averages of
    length ``period`` (a loess-free approximation of STL's inner loop) and the
    seasonal component is the mean detrended value at each cycle position.
    """
    y = pd.Series(list(values), dtype=float).reset_index(drop=True)
    n = len(y)
    positions = pd.Series([i % period for i in range(n)], dtype=int)
    seasonal = pd.Series(0.0, index=y.index)
    trend = pd.Series(float(y.mean()) if n else 0.0, index=y.index)

    for _ in range(iterations):
        deseasonal = y - seasonal
        trend = deseasonal.rolling(window=period, center=True, min_periods=1).mean()
        trend = trend.rolling(window=period, center=True, min_periods=1).mean()
        detrended = y - trend
        cycle = detrended.groupby(positions).mean()
        cycle = cycle - cycle.mean()
        seasonal = positions.map(cycle).astype(float)

    residual = y - trend - seasonal
    return pd.DataFrame({
        "observed": y,
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
    })


def _holiday_dates() -> Set[date]:
    holidays: Set[date] = set()
    for start, end in HOLIDAY_RANGES:
        current = date.fromisoformat(start)
        last = date.fromisoformat(end)
        while current <= last:
            holidays.add(current)
            current += timedelta(days=1)
    return holidays


def _build_simulated_year(average_orders: float) -> pd.DataFrame:
    """Simulate a daily order series whose mean equals ``average_orders``."""
    start = date.fromisoformat(SIMULATION_START)
    holidays = _holiday_dates()
    rows = []
    for i in range(SIMULATION_DAYS):
        day = start + timedelta(days=i)
        factor = DAY_OF_WEEK_FACTORS[day.weekday()]
        is_holiday = day in holidays
        if is_holiday:
            factor *= HOLIDAY_MULTIPLIER
        noise = 1.0 + 0.02 * math.sin(i * 0.7)  # deterministic small fluctuation
        rows.append({
            "date": day,
            "dow": day.weekday(),
            "is_weekend": day.weekday() >= 5,
            "is_holiday": bool(is_holiday),
            "raw": factor * noise,
        })
    frame = pd.DataFrame(rows)
    raw_mean = float(frame["raw"].mean())
    scale = average_orders / raw_mean if raw_mean > 0 else 0.0
    frame["orders"] = frame["raw"] * scale
    return frame


def _mean_or_zero(series: pd.Series) -> float:
    return float(series.mean()) if len(series) else 0.0


def predict_daily_orders(project) -> dict:
    """Predict average daily orders and fluctuation curves for a project."""
    exposure_factor = location_exposure_factor(project.business_circle_type)
    exposed_customers = max(0.0, float(project.daily_customers)) * exposure_factor

    match_score = category_match_score(project.categories)
    in_store_rate = _clamp(float(project.conversion_rate) * (0.9 + 0.2 * match_score), 0.0, 1.0)

    subsidy_rate = _clamp(float(project.platform_subsidy_rate), 0.0, 1.0)
    price_multiplier = 1.0 + float(project.price_elasticity) * subsidy_rate
    order_conversion = _clamp(BASE_ORDER_CONVERSION * price_multiplier, 0.0, 1.0)

    base_orders = exposed_customers * in_store_rate * order_conversion
    predicted_orders = base_orders * float(project.category_influence_factor)
    subsidized_price = float(project.avg_item_price) * (1.0 - subsidy_rate)

    year = _build_simulated_year(predicted_orders)
    decomposition = stl_decompose(year["orders"], period=7)
    year["fitted"] = (decomposition["trend"] + decomposition["seasonal"]).values

    weekday_mask = (~year["is_weekend"]) & (~year["is_holiday"])
    weekend_mask = year["is_weekend"] & (~year["is_holiday"])
    holiday_mask = year["is_holiday"]
    fluctuation_curves = {
        "weekday": _mean_or_zero(year.loc[weekday_mask, "fitted"]),
        "weekend": _mean_or_zero(year.loc[weekend_mask, "fitted"]),
        "holiday": _mean_or_zero(year.loc[holiday_mask, "fitted"]),
    }
    weekly_profile = (year.groupby("dow")["fitted"].mean()
                      .reindex(range(7)).fillna(0.0).astype(float).tolist())

    sample = year.head(28)
    return {
        "exposure_factor": float(exposure_factor),
        "exposed_customers": float(exposed_customers),
        "category_match_score": float(match_score),
        "in_store_conversion_rate": float(in_store_rate),
        "order_conversion_rate": float(order_conversion),
        "platform_subsidy_rate": float(subsidy_rate),
        "price_elasticity": float(project.price_elasticity),
        "price_sensitivity_multiplier": float(price_multiplier),
        "category_influence_factor": float(project.category_influence_factor),
        "base_daily_orders": float(base_orders),
        "predicted_daily_orders": float(predicted_orders),
        "subsidized_unit_price": float(subsidized_price),
        "fluctuation_curves": fluctuation_curves,
        "weekly_profile": weekly_profile,
        "weekday_names": list(WEEKDAY_NAMES),
        "sample_dates": [d.isoformat() for d in sample["date"]],
        "sample_daily_orders": [float(v) for v in sample["orders"]],
    }
