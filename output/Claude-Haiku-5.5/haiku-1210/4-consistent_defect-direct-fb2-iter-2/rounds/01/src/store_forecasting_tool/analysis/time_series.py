"""Simplified STL (seasonal-trend decomposition) for order fluctuation curves."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from ..core.defaults import HOLIDAY_MULTIPLIER, STL_PERIOD, SYNTHETIC_WEEKS, WEEKDAY_PROFILE

REFERENCE_START = "2024-01-01"  # a Monday, so day-of-week index 0 = Monday
DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def build_reference_series(weeks: int = SYNTHETIC_WEEKS,
                           base_level: float = 100.0) -> Tuple[pd.Series, pd.Series]:
    """Build a deterministic reference daily order series with a holiday block.

    Returns the order series and a boolean holiday mask on the same index.
    """
    index = pd.date_range(REFERENCE_START, periods=weeks * 7, freq="D")
    profile = np.asarray(WEEKDAY_PROFILE, dtype=float)
    profile = profile / profile.mean()
    dow = np.asarray(index.dayofweek)
    values = base_level * profile[dow]

    holiday = np.zeros(len(index), dtype=bool)
    start = (weeks // 2) * 7
    holiday[start:start + 3] = True
    values = np.where(holiday, values * HOLIDAY_MULTIPLIER, values)

    return (pd.Series(values, index=index, name="orders"),
            pd.Series(holiday, index=index, name="holiday"))


def stl_decompose(series: pd.Series, period: int = STL_PERIOD, n_iter: int = 3,
                  exclude: Optional[pd.Series] = None) -> pd.DataFrame:
    """Additive STL-style decomposition with a robust (excluded-point) option.

    Components: trend (centred rolling mean), seasonal (day-of-week cycle
    subseries means) and residual. Points flagged in ``exclude`` do not
    influence the seasonal estimate and are replaced by fitted values in
    subsequent iterations, so holiday spikes do not contaminate the trend.
    """
    if period != 7:
        raise ValueError("Only weekly (period=7) decomposition is supported.")
    y = series.astype(float)
    if exclude is None:
        excluded = pd.Series(False, index=y.index)
    else:
        excluded = exclude.reindex(y.index).fillna(False).astype(bool)
    use = ~excluded

    dow = pd.Series(np.asarray(y.index.dayofweek), index=y.index)
    window = 2 * period + 1
    seasonal = pd.Series(0.0, index=y.index)
    work = y.copy()

    for _ in range(n_iter):
        trend = work.rolling(window, center=True, min_periods=1).mean()
        detrended = (y - trend)[use]
        cycle = detrended.groupby(dow[use]).mean()
        raw = dow.map(cycle).astype(float)
        seasonal = raw - raw[use].mean()
        fitted = trend + seasonal
        work = y.where(use, fitted)

    trend = work.rolling(window, center=True, min_periods=1).mean()
    residual = y - trend - seasonal
    return pd.DataFrame({
        "observed": y,
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
    })


def build_fluctuation_curves() -> Dict[str, object]:
    """Derive weekday / weekend / holiday order multipliers via STL.

    Multipliers are relative to the average daily order volume (average ~1.0).
    """
    series, holiday = build_reference_series()
    decomposition = stl_decompose(series, exclude=holiday)

    level = float(decomposition["trend"].mean())
    dow_seasonal = decomposition["seasonal"].groupby(
        np.asarray(decomposition.index.dayofweek)).mean()
    daily_curve: List[float] = [
        round(1.0 + float(dow_seasonal.get(day, 0.0)) / level, 4) for day in range(7)
    ]

    hol_mask = holiday.reindex(decomposition.index).astype(bool)
    hol_part = decomposition[hol_mask]
    holiday_ratio = hol_part["observed"] / (hol_part["trend"] + hol_part["seasonal"])
    holiday_factor = float(holiday_ratio.mean())

    weekday = float(np.mean(daily_curve[:5]))
    weekend = float(np.mean(daily_curve[5:]))
    return {
        "weekday": round(weekday, 4),
        "weekend": round(weekend, 4),
        "holiday": round(holiday_factor, 4),
        "daily_curve": daily_curve,
        "daily_labels": list(DAY_LABELS),
    }
