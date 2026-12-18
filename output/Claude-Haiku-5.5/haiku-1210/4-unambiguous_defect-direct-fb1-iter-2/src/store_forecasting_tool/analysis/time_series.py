"""STL-style seasonal decomposition (pandas only) for weekday / weekend / holiday curves."""
from __future__ import annotations

import random
from functools import lru_cache
from typing import Dict, List, Sequence

import pandas as pd

WEEK_PERIOD = 7
HISTORY_DAYS = 28
HISTORY_SEED = 2024
# Reference weekday pattern (Mon..Sun) used to generate the synthetic order history.
REFERENCE_DOW_WEIGHTS = (0.85, 0.90, 0.95, 1.00, 1.10, 1.25, 1.20)
# Positions inside the 28-day synthetic history that are public holidays.
SYNTHETIC_HOLIDAY_DAYS = (9, 10, 11)
SYNTHETIC_HOLIDAY_MULTIPLIER = 1.35


def stl_decompose(
    values: Sequence[float], period: int = WEEK_PERIOD, iterations: int = 3
) -> Dict[str, object]:
    """Iterative STL-style decomposition: trend (centred moving average) + seasonal + residual.

    The seasonal pattern is normalised so that its mean over one period equals 1.
    """
    series = pd.Series([float(v) for v in values], dtype=float)
    if len(series) < 2 * period:
        raise ValueError("At least two full periods are required for decomposition.")

    seasonal_full = pd.Series(1.0, index=series.index)
    pattern: List[float] = [1.0] * period
    trend = series.copy()
    for _ in range(iterations):
        deseasonalized = series / seasonal_full
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
        ratio = series / trend
        raw = [float(ratio.iloc[p::period].mean()) for p in range(period)]
        mean_raw = sum(raw) / period
        pattern = [r / mean_raw for r in raw]
        seasonal_full = pd.Series(
            [pattern[i % period] for i in range(len(series))], index=series.index
        )
    residual = series / (trend * seasonal_full)
    return {
        "trend": trend.tolist(),
        "seasonal": seasonal_full.tolist(),
        "pattern": pattern,
        "residual": residual.tolist(),
    }


def build_synthetic_history(days: int = HISTORY_DAYS, seed: int = HISTORY_SEED) -> List[float]:
    """Generate a reproducible 4-week normalised order history starting on a Monday."""
    rng = random.Random(seed)
    values: List[float] = []
    for day in range(days):
        weekday_weight = REFERENCE_DOW_WEIGHTS[day % WEEK_PERIOD]
        holiday = SYNTHETIC_HOLIDAY_MULTIPLIER if day in SYNTHETIC_HOLIDAY_DAYS else 1.0
        noise = rng.gauss(1.0, 0.03)
        values.append(max(weekday_weight * holiday * noise, 1e-6))
    return values


@lru_cache(maxsize=1)
def _compute_profile_cached() -> Dict[str, object]:
    history = build_synthetic_history()
    decomposition = stl_decompose(history)
    pattern: List[float] = list(decomposition["pattern"])  # type: ignore[arg-type]
    seasonal: List[float] = list(decomposition["seasonal"])  # type: ignore[arg-type]

    deseasonalized = [v / s for v, s in zip(history, seasonal)]
    holiday_idx = [i for i in range(len(history)) if i in SYNTHETIC_HOLIDAY_DAYS]
    other_idx = [i for i in range(len(history)) if i not in SYNTHETIC_HOLIDAY_DAYS]
    holiday_mean = sum(deseasonalized[i] for i in holiday_idx) / len(holiday_idx)
    other_mean = sum(deseasonalized[i] for i in other_idx) / len(other_idx)

    weekday_index = sum(pattern[0:5]) / 5.0
    weekend_index = sum(pattern[5:7]) / 2.0
    holiday_index = holiday_mean / other_mean if other_mean > 0 else 1.0
    return {
        "weekly_pattern": [round(p, 4) for p in pattern],
        "weekday_index": round(weekday_index, 4),
        "weekend_index": round(weekend_index, 4),
        "holiday_index": round(holiday_index, 4),
    }


def compute_period_profile() -> Dict[str, object]:
    """Seasonal indices (relative to the average day) for each time period."""
    return dict(_compute_profile_cached())


def build_order_curves(base_orders: float) -> Dict[str, object]:
    """Scale the seasonal profile by a base daily order volume."""
    profile = compute_period_profile()
    pattern: List[float] = list(profile["weekly_pattern"])  # type: ignore[arg-type]
    weekday_index = float(profile["weekday_index"])  # type: ignore[arg-type]
    weekend_index = float(profile["weekend_index"])  # type: ignore[arg-type]
    holiday_index = float(profile["holiday_index"])  # type: ignore[arg-type]
    return {
        "weekly_order_curve": [round(base_orders * p, 2) for p in pattern],
        "period_orders": {
            "weekday": round(base_orders * weekday_index, 2),
            "weekend": round(base_orders * weekend_index, 2),
            "holiday": round(base_orders * holiday_index, 2),
        },
        "period_indices": {
            "weekday": weekday_index,
            "weekend": weekend_index,
            "holiday": holiday_index,
        },
    }
