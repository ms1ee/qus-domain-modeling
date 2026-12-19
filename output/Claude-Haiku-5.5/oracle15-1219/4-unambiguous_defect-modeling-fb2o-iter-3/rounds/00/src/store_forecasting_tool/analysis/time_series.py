"""STL-style seasonal-trend decomposition of daily order series (pure Python)."""

from __future__ import annotations

from typing import Dict, List, Sequence

SEASON_LENGTH = 7
WEEKDAY_PROFILE = (0.92, 0.94, 0.96, 1.00, 1.12, 1.30, 1.22)  # Mon..Sun
HOLIDAY_UPLIFT = 1.45
DEFAULT_HOLIDAY_DAYS = (10, 11, 12)


def moving_average(values: Sequence[float], window: int) -> List[float]:
    """Centred moving average; the window shrinks at the series edges."""
    n = len(values)
    half = window // 2
    result = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        result.append(sum(segment) / len(segment))
    return result


def decompose_series(values: Sequence[float], period: int = SEASON_LENGTH,
                     iterations: int = 3) -> Dict[str, object]:
    """Iteratively split a series into trend, seasonal and residual components.

    The seasonal component is estimated per position within the period
    (inner-loop style of STL) and re-centred to zero mean on every pass.
    """
    n = len(values)
    if period < 2 or n < 2 * period:
        raise ValueError("Series is too short for the requested period")
    seasonal = [0.0] * n
    trend = moving_average(values, period)
    profile = [0.0] * period
    for _ in range(iterations):
        deseasonalised = [v - s for v, s in zip(values, seasonal)]
        trend = moving_average(deseasonalised, period)
        detrended = [v - t for v, t in zip(values, trend)]
        pos_sum = [0.0] * period
        pos_cnt = [0] * period
        for i, value in enumerate(detrended):
            pos_sum[i % period] += value
            pos_cnt[i % period] += 1
        profile = [pos_sum[p] / pos_cnt[p] for p in range(period)]
        centre = sum(profile) / period
        profile = [m - centre for m in profile]
        seasonal = [profile[i % period] for i in range(n)]
    residual = [v - t - s for v, t, s in zip(values, trend, seasonal)]
    return {
        "trend": trend,
        "seasonal": seasonal,
        "seasonal_profile": profile,
        "residual": residual,
    }


def build_history(base_orders: float, weeks: int = 8,
                  holiday_days: Sequence[int] = DEFAULT_HOLIDAY_DAYS) -> List[float]:
    """Synthetic daily order history around the base level.

    Day 0 is a Monday. Weekly profile is normalised so the mean equals base_orders,
    and the holiday days carry an uplift.
    """
    mean_profile = sum(WEEKDAY_PROFILE) / len(WEEKDAY_PROFILE)
    history = []
    for day in range(weeks * SEASON_LENGTH):
        value = base_orders * WEEKDAY_PROFILE[day % SEASON_LENGTH] / mean_profile
        if day in holiday_days:
            value *= HOLIDAY_UPLIFT
        history.append(value)
    return history


def summarize_volume_curves(history: Sequence[float], decomposition: Dict[str, object],
                            holiday_days: Sequence[int] = DEFAULT_HOLIDAY_DAYS) -> Dict[str, object]:
    """Turn decomposition output into weekday / weekend / holiday fluctuation curves."""
    trend = decomposition["trend"]
    profile = decomposition["seasonal_profile"]
    level = sum(trend) / len(trend)
    indices = [d for d in holiday_days if 0 <= d < len(history)]
    holiday_index = HOLIDAY_UPLIFT
    if indices and level > 0:
        observed = sum(history[d] for d in indices) / len(indices)
        baseline = sum(trend[d] for d in indices) / len(indices)
        if baseline > 0:
            holiday_index = observed / baseline
    weekday = [round(level + profile[d], 2) for d in range(5)]
    weekend = [round(level + profile[d], 2) for d in (5, 6)]
    holiday = [round(level * holiday_index, 2)]
    return {
        "weekday": weekday,
        "weekend": weekend,
        "holiday": holiday,
        "holiday_index": round(holiday_index, 3),
        "level": round(level, 2),
    }
