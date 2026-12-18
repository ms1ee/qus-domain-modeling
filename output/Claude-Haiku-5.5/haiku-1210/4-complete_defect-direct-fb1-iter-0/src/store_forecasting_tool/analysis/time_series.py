"""STL-style seasonal decomposition used to build weekday / weekend / holiday fluctuation curves.

The decomposition is implemented with pandas only (no statsmodels): an iterative
loess-free STL approximation in which the trend is a centred moving average of one
period and the seasonal component is the mean detrended value per day of week.
A deterministic synthetic 8-week order history (with a holiday block) is used as the
reference series for the seasonal pattern.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

import pandas as pd

DEFAULT_SEED = 2024
DECOMPOSITION_PERIOD = 7
INNER_ITERATIONS = 3
HISTORY_START = date(2024, 1, 1)
HISTORY_DAYS = 56
HOLIDAY_OFFSETS = (21, 22, 23)
HOLIDAY_MULTIPLIER = 1.35
NOISE_AMPLITUDE = 0.03
WEEKLY_GROWTH = 0.001
# Relative demand by weekday (Mon..Sun) typical for dining-out categories
WEEKDAY_PROFILE = (1.00, 1.00, 1.00, 1.02, 1.12, 1.25, 1.20)
DAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def generate_synthetic_history(seed: int = DEFAULT_SEED) -> pd.DataFrame:
    """Build a deterministic daily order-index history with weekday and holiday effects."""
    rng = random.Random(seed)
    rows: list[tuple[pd.Timestamp, float, bool]] = []
    for offset in range(HISTORY_DAYS):
        current = HISTORY_START + timedelta(days=offset)
        is_holiday = offset in HOLIDAY_OFFSETS
        value = 100.0 * WEEKDAY_PROFILE[current.weekday()]
        if is_holiday:
            value *= HOLIDAY_MULTIPLIER
        value *= 1.0 + WEEKLY_GROWTH * offset
        value *= 1.0 + rng.uniform(-NOISE_AMPLITUDE, NOISE_AMPLITUDE)
        rows.append((pd.Timestamp(current), value, is_holiday))
    frame = pd.DataFrame(rows, columns=["date", "orders", "is_holiday"])
    frame["is_holiday"] = frame["is_holiday"].astype(bool)
    return frame.set_index("date")


def stl_like_decompose(
    series: pd.Series,
    period: int = DECOMPOSITION_PERIOD,
    inner_iterations: int = INNER_ITERATIONS,
) -> pd.DataFrame:
    """Decompose a daily series into trend, seasonal and residual components.

    Returns a DataFrame with columns: observed, trend, seasonal, residual.
    """
    values = series.astype(float)
    dow = pd.Series(values.index.dayofweek, index=values.index)
    seasonal = pd.Series(1.0, index=values.index)
    trend = values.copy()
    for _ in range(max(1, inner_iterations)):
        deseasonalized = values / seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
        detrended = values / trend
        profile = detrended.groupby(dow).mean().reindex(range(7)).fillna(1.0)
        profile = profile / profile.mean()
        seasonal = dow.map(profile).astype(float)
    residual = values / (trend * seasonal)
    return pd.DataFrame(
        {"observed": values, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def build_period_profile(seed: int = DEFAULT_SEED) -> dict:
    """Derive weekday / weekend / holiday multipliers and a Mon..Sun daily curve.

    All multipliers are relative to the average daily level (mean of the daily curve is 1).
    """
    history = generate_synthetic_history(seed)
    decomposition = stl_like_decompose(history["orders"])
    dow = decomposition.index.dayofweek
    by_dow = decomposition.groupby(dow)["seasonal"].mean().reindex(range(7)).fillna(1.0)
    curve = [float(by_dow.loc[i]) for i in range(7)]

    holiday_mask = history["is_holiday"].astype(bool)
    if holiday_mask.any():
        holiday_factor = float(decomposition.loc[holiday_mask, "residual"].mean())
    else:
        holiday_factor = 1.0

    weekday_factor = sum(curve[:5]) / 5.0
    weekend_factor = sum(curve[5:]) / 2.0
    return {
        "weekday": weekday_factor,
        "weekend": weekend_factor,
        "holiday": holiday_factor,
        "daily_curve": curve,
        "daily_labels": list(DAY_LABELS),
        "trend_level": float(decomposition["trend"].mean()),
    }
