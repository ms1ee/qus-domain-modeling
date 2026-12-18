"""STL-style time series decomposition and period volume fluctuation curves."""

from __future__ import annotations

import random
from typing import Any, Dict, List, Sequence

import pandas as pd

SEASON_PERIOD = 7
HISTORY_WEEKS = 8
DEFAULT_SEED = 2024
WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
# Relative weekly demand pattern (Mon..Sun); normalised to mean 1 when used.
WEEKDAY_PATTERN = [0.92, 0.90, 0.94, 0.98, 1.10, 1.28, 1.22]
HOLIDAY_UPLIFT = 1.30
NOISE_LEVEL = 0.05
WEEKDAY_DAY_COUNT = 5
WEEKEND_DAY_COUNT = 2
HOLIDAY_DAY_COUNT = 1  # representative holiday day, excluded from the weekly average


def stl_decompose(
    values: Sequence[float], period: int = SEASON_PERIOD, iterations: int = 3
) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components.

    A simplified STL: the trend is a centred rolling mean over one period,
    the seasonal component is the zero-mean average of detrended values per
    cycle position, and the procedure is iterated to refine both components.
    """
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n == 0:
        return {"trend": [], "seasonal": [], "residual": []}

    positions = pd.Series([i % period for i in range(n)], dtype=int)
    seasonal = pd.Series(0.0, index=series.index)
    trend = pd.Series(float(series.mean()), index=series.index)

    for _ in range(iterations):
        deseasonalised = series - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        detrended = series - trend
        cycle_means = detrended.groupby(positions).mean()
        cycle_means = cycle_means - cycle_means.mean()
        seasonal = positions.map(cycle_means).astype(float)

    residual = series - trend - seasonal
    return {
        "trend": [round(float(x), 4) for x in trend.tolist()],
        "seasonal": [round(float(x), 4) for x in seasonal.tolist()],
        "residual": [round(float(x), 4) for x in residual.tolist()],
    }


def synthesize_history(base_daily_orders: float, weeks: int, seed: int) -> List[float]:
    """Create a deterministic daily order history around the base level."""
    rng = random.Random(seed)
    mean_pattern = sum(WEEKDAY_PATTERN) / len(WEEKDAY_PATTERN)
    normalised = [p / mean_pattern for p in WEEKDAY_PATTERN]
    history: List[float] = []
    for _ in range(weeks):
        for day in range(SEASON_PERIOD):
            noise = 1.0 + rng.uniform(-NOISE_LEVEL, NOISE_LEVEL)
            history.append(base_daily_orders * normalised[day] * noise)
    return history


def _period_block(period_type: str, day_count: int, labels: List[str], values: List[float]) -> Dict[str, Any]:
    average = sum(values) / len(values) if values else 0.0
    return {
        "period_type": period_type,
        "day_count": day_count,
        "labels": labels,
        "daily_orders": [round(v, 2) for v in values],
        "average_daily_orders": round(average, 2),
    }


def build_period_curves(
    base_daily_orders: float, weeks: int = HISTORY_WEEKS, seed: int = DEFAULT_SEED
) -> Dict[str, Any]:
    """Build order volume fluctuation curves for weekday, weekend and holiday periods."""
    base = max(float(base_daily_orders), 0.0)
    history = synthesize_history(base, weeks, seed)
    decomposition = stl_decompose(history, SEASON_PERIOD)

    level = sum(history) / len(history) if history else 0.0
    seasonal_profile = decomposition["seasonal"][:SEASON_PERIOD]
    profile = [level + s for s in seasonal_profile]
    if len(profile) < SEASON_PERIOD:
        profile = [base] * SEASON_PERIOD

    weekday = _period_block(
        "weekday", WEEKDAY_DAY_COUNT, WEEKDAY_LABELS[:5], profile[:5]
    )
    weekend = _period_block(
        "weekend", WEEKEND_DAY_COUNT, WEEKDAY_LABELS[5:], profile[5:]
    )
    holiday = _period_block(
        "holiday",
        HOLIDAY_DAY_COUNT,
        WEEKDAY_LABELS,
        [v * HOLIDAY_UPLIFT for v in profile],
    )
    weighted = (
        WEEKDAY_DAY_COUNT * weekday["average_daily_orders"]
        + WEEKEND_DAY_COUNT * weekend["average_daily_orders"]
    ) / SEASON_PERIOD

    return {
        "method": "STL-style decomposition (rolling trend + cycle-mean seasonal)",
        "period": SEASON_PERIOD,
        "weekday": weekday,
        "weekend": weekend,
        "holiday": holiday,
        "weighted_average_daily_orders": round(weighted, 2),
        "decomposition": {
            "trend": decomposition["trend"],
            "seasonal": decomposition["seasonal"],
            "residual": decomposition["residual"],
        },
    }
