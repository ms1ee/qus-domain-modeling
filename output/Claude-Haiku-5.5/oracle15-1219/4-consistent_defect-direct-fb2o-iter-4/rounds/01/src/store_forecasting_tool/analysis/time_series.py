"""Time-series decomposition (STL-style) for daily order fluctuation curves.

No statsmodels is available, so the STL decomposition is implemented directly:
the trend is a centred moving average of one seasonal period and the seasonal
component is obtained by cycle-subseries averaging of the detrended series,
iterated a few times as in STL's inner loop.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
TYPICAL_WEEKLY_PROFILE = (0.92, 0.90, 0.94, 0.98, 1.10, 1.22, 1.14)
HISTORY_WEEKS = 8
HOLIDAY_CYCLE_DAYS = 28
HOLIDAY_OFFSETS = (20, 21)   # a two-day holiday every four weeks
NOISE_SD = 0.03
RANDOM_SEED = 20240101


def stl_decompose(series: pd.Series | np.ndarray, period: int = 7, iterations: int = 2) -> pd.DataFrame:
    """Decompose a series into trend, seasonal, and residual components.

    Returns a DataFrame with columns ``observed``, ``trend``, ``seasonal``, ``resid``.
    """
    y = pd.Series(np.asarray(series, dtype=float))
    n = len(y)
    if period < 2 or n < 2 * period:
        raise ValueError("series must contain at least two full seasonal periods")
    positions = np.arange(n) % period
    seasonal = pd.Series(np.zeros(n))
    trend = y.copy()
    for _ in range(iterations):
        trend = (y - seasonal).rolling(period, center=True, min_periods=1).mean()
        detrended = y - trend
        cycle_means = detrended.groupby(positions).mean()
        cycle_means = cycle_means - cycle_means.mean()
        seasonal = pd.Series(cycle_means.reindex(positions).to_numpy())
    resid = y - trend - seasonal
    return pd.DataFrame({"observed": y, "trend": trend, "seasonal": seasonal, "resid": resid})


def build_fluctuation_curves(base_daily_orders: float, holiday_uplift: float = 1.3) -> dict:
    """Build weekday, weekend, and holiday order curves around a base daily volume.

    No historical sales are stored by the tool, so a synthetic history is generated
    from the typical weekly profile, holiday uplift, and seeded noise. It is then
    decomposed with :func:`stl_decompose` to obtain the day-of-week indices and the
    holiday ratio. The weekly average of the curve equals ``base_daily_orders``.
    """
    base = float(base_daily_orders)
    if base <= 0:
        zero_curve = {name: 0.0 for name in WEEKDAY_NAMES}
        return {
            "weekly_curve": zero_curve,
            "weekday_orders": 0.0,
            "weekend_orders": 0.0,
            "holiday_orders": 0.0,
            "holiday_uplift_estimated": 0.0,
        }

    days = np.arange(HISTORY_WEEKS * 7)
    weekday_pos = days % 7
    holiday_mask = np.isin(days % HOLIDAY_CYCLE_DAYS, HOLIDAY_OFFSETS)
    rng = np.random.default_rng(RANDOM_SEED)
    noise = 1.0 + rng.normal(0.0, NOISE_SD, days.size)
    profile = np.asarray(TYPICAL_WEEKLY_PROFILE, dtype=float)
    history = base * profile[weekday_pos] * np.where(holiday_mask, holiday_uplift, 1.0) * noise

    decomposition = stl_decompose(history, period=7)
    seasonal_by_dow = decomposition["seasonal"].groupby(weekday_pos).mean().to_numpy()
    mean_trend = float(decomposition["trend"].mean())
    raw_index = 1.0 + seasonal_by_dow / mean_trend
    index = raw_index / raw_index.mean()

    deseasonalized = history / index[weekday_pos]
    holiday_ratio = float(deseasonalized[holiday_mask].mean() / deseasonalized[~holiday_mask].mean())

    weekly_curve = {WEEKDAY_NAMES[i]: float(base * index[i]) for i in range(7)}
    return {
        "weekly_curve": weekly_curve,
        "weekday_orders": float(base * index[:5].mean()),
        "weekend_orders": float(base * index[5:].mean()),
        "holiday_orders": float(base * holiday_ratio),
        "holiday_uplift_estimated": holiday_ratio,
    }
