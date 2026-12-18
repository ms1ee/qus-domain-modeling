"""Time-series decomposition (STL-style) for order fluctuation curves.

The decomposition is a pure-Python/pandas implementation of the STL idea:
an iterative inner loop that estimates the trend by centred moving averages
and the seasonal component by averaging detrended values per period phase.
The robust outer loop of full STL is omitted. When no real history is
supplied, a calibrated default weekly profile with holiday uplift is used as
synthetic history.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

import pandas as pd

WEEK_LENGTH = 7
WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
SYNTHETIC_WEEK_PROFILE = (0.90, 0.92, 0.95, 1.00, 1.10, 1.25, 1.18)
HOLIDAY_UPLIFT_TRUE = 1.30
HOLIDAY_DAY_INDICES = (9, 10, 11, 37, 38, 39)
HISTORY_WEEKS = 8


def _mean(values: Sequence[float], default: float = 0.0) -> float:
    values = list(values)
    return sum(values) / len(values) if values else default


def build_synthetic_history(base_orders: float = 1.0, weeks: int = HISTORY_WEEKS) -> Tuple[pd.Series, List[bool]]:
    """Synthetic daily order history with a weekly profile and holiday blocks."""
    holidays = set(HOLIDAY_DAY_INDICES)
    values: List[float] = []
    mask: List[bool] = []
    for day in range(weeks * WEEK_LENGTH):
        is_holiday = day in holidays
        profile = SYNTHETIC_WEEK_PROFILE[day % WEEK_LENGTH]
        multiplier = HOLIDAY_UPLIFT_TRUE if is_holiday else 1.0
        values.append(base_orders * profile * multiplier)
        mask.append(is_holiday)
    return pd.Series(values, name="orders", dtype=float), mask


def _centered_moving_average(series: pd.Series, period: int) -> pd.Series:
    ma = series.rolling(window=period, center=True, min_periods=1).mean()
    if period % 2 == 0:
        ma = ma.rolling(window=2, center=True, min_periods=1).mean()
    return ma.bfill().ffill()


def stl_decompose(series, period: int = WEEK_LENGTH, inner_iterations: int = 3) -> pd.DataFrame:
    """Decompose a series into trend, seasonal and residual components."""
    y = pd.Series(list(series), dtype=float)
    n = len(y)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")
    # Phase labels are wrapped in a Series aligned with y so that groupby treats
    # them as group keys (a bare list would be matched against index labels).
    phase = pd.Series([i % period for i in range(n)], index=y.index, dtype=int)
    seasonal = pd.Series(0.0, index=y.index)
    trend = pd.Series(float(y.mean()), index=y.index)
    for _ in range(inner_iterations):
        trend = _centered_moving_average(y - seasonal, period)
        detrended = y - trend
        means = detrended.groupby(phase).mean()
        centered = means - means.mean()
        seasonal = pd.Series([float(centered.loc[p]) for p in phase.tolist()], index=y.index)
    residual = y - trend - seasonal
    return pd.DataFrame(
        {"observed": y, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def build_fluctuation_curves(
    base_orders: float,
    history: Optional[Sequence[float]] = None,
    holiday_mask: Optional[Sequence[bool]] = None,
) -> Dict[str, object]:
    """Order volume curves for weekdays, weekends and holidays.

    The curves are scaled so that the average over a week equals base_orders.
    If ``history`` is given (daily order counts), it is decomposed instead of
    the synthetic default history; ``holiday_mask`` marks holiday days.
    """
    base = max(float(base_orders), 0.0)
    if history is None:
        history, holiday_mask = build_synthetic_history(1.0)
    series = pd.Series(list(history), dtype=float).reset_index(drop=True)
    mask = list(holiday_mask) if holiday_mask is not None else [False] * len(series)
    if len(mask) != len(series):
        raise ValueError("holiday_mask must match the history length")

    decomposition = stl_decompose(series, WEEK_LENGTH)
    fitted = decomposition["trend"] + decomposition["seasonal"]
    level = float(decomposition["trend"].mean())
    if level <= 0:
        raise ValueError("history must have a positive level")

    day_values: Dict[int, List[float]] = {d: [] for d in range(WEEK_LENGTH)}
    holiday_ratios: List[float] = []
    normal_ratios: List[float] = []
    for i in range(len(series)):
        fit_i = float(fitted.iloc[i])
        if fit_i <= 0:
            continue
        if mask[i]:
            holiday_ratios.append(float(series.iloc[i]) / fit_i)
        else:
            normal_ratios.append(float(series.iloc[i]) / fit_i)
            day_values[i % WEEK_LENGTH].append(fit_i / level)

    daily = [_mean(day_values[d], 1.0) for d in range(WEEK_LENGTH)]
    mean_daily = _mean(daily, 1.0)
    normalized = [v / mean_daily for v in daily] if mean_daily > 0 else [1.0] * WEEK_LENGTH

    weekday_index = _mean(normalized[:5], 1.0)
    weekend_index = _mean(normalized[5:], 1.0)
    if holiday_ratios and normal_ratios and _mean(normal_ratios) > 0:
        uplift = _mean(holiday_ratios) / _mean(normal_ratios)
    else:
        uplift = 1.0

    return {
        "weekday": round(base * weekday_index, 2),
        "weekend": round(base * weekend_index, 2),
        "holiday": round(base * uplift, 2),
        "uplift_factor": round(uplift, 3),
        "daily_profile": {
            WEEKDAY_NAMES[d]: round(base * normalized[d], 2) for d in range(WEEK_LENGTH)
        },
    }
