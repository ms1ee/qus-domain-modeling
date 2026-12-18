"""STL-style seasonal decomposition (pure Python) and volume fluctuation curves."""

from __future__ import annotations

import statistics
from typing import Dict, List, Sequence

WEEKDAY_PATTERN = (0.92, 0.94, 0.95, 0.97, 1.08, 1.22, 1.12)  # Mon..Sun
HOLIDAY_PROFILE = {"pre_holiday": 1.10, "holiday": 1.35, "post_holiday": 0.95}
SYNTHETIC_CYCLE_WEEKS = 4
DAILY_GROWTH_RATE = 0.002
SEASONAL_PERIOD = 7


def _odd_window(window: int) -> int:
    window = max(3, int(window))
    return window if window % 2 == 1 else window + 1


def _centered_weighted_mean(values: Sequence[float], weights: Sequence[float], window: int) -> List[float]:
    n = len(values)
    half = window // 2
    out: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        den = sum(weights[lo:hi])
        if den > 1e-12:
            num = sum(values[j] * weights[j] for j in range(lo, hi))
            out.append(num / den)
        else:
            out.append(sum(values[lo:hi]) / (hi - lo))
    return out


def stl_decompose(values: Sequence[float], period: int = SEASONAL_PERIOD,
                  robust_iterations: int = 2) -> Dict[str, List[float]]:
    """Simplified robust STL decomposition into trend, seasonal and residual parts."""
    y = [float(v) for v in values]
    n = len(y)
    if period < 2:
        raise ValueError("period must be at least 2")
    if n < 2 * period:
        raise ValueError("at least two full seasonal cycles are required")

    window = _odd_window(period)
    weights = [1.0] * n
    trend: List[float] = [0.0] * n
    pattern: List[float] = [0.0] * period
    seasonal: List[float] = [0.0] * n
    residual: List[float] = [0.0] * n

    for _ in range(robust_iterations + 1):
        trend = _centered_weighted_mean(y, weights, window)
        detrended = [y[i] - trend[i] for i in range(n)]

        pattern = [0.0] * period
        for p in range(period):
            idxs = [i for i in range(n) if i % period == p]
            wsum = sum(weights[i] for i in idxs)
            if wsum > 1e-12:
                pattern[p] = sum(detrended[i] * weights[i] for i in idxs) / wsum
            else:
                pattern[p] = sum(detrended[i] for i in idxs) / len(idxs)
        mean_p = sum(pattern) / period
        pattern = [x - mean_p for x in pattern]

        seasonal = [pattern[i % period] for i in range(n)]
        residual = [y[i] - trend[i] - seasonal[i] for i in range(n)]

        scale = 6.0 * statistics.median([abs(r) for r in residual])
        if scale <= 1e-12:
            weights = [1.0] * n
            break
        weights = [(1 - max(-1.0, min(1.0, r / scale)) ** 2) ** 2 for r in residual]

    return {
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
        "seasonal_pattern": pattern,
    }


def _curve(period_type: str, factors: List[float], base: float) -> Dict[str, object]:
    return {
        "period_type": period_type,
        "fluctuation_values": [round(f, 4) for f in factors],
        "predicted_orders": [round(f * base, 2) for f in factors],
    }


def build_volume_curves(base_daily_orders: float) -> List[Dict[str, object]]:
    """Build weekday, weekend and holiday fluctuation curves via STL decomposition."""
    base = max(float(base_daily_orders), 0.0)
    n_days = SYNTHETIC_CYCLE_WEEKS * SEASONAL_PERIOD
    synthetic = [
        base * WEEKDAY_PATTERN[d % SEASONAL_PERIOD] * (1 + DAILY_GROWTH_RATE * d)
        for d in range(n_days)
    ]
    decomposition = stl_decompose(synthetic, period=SEASONAL_PERIOD)
    trend_level = sum(decomposition["trend"]) / n_days
    pattern = decomposition["seasonal_pattern"]

    if trend_level > 1e-9:
        raw = [1.0 + s / trend_level for s in pattern]
    else:
        raw = [1.0] * SEASONAL_PERIOD
    mean_raw = sum(raw) / SEASONAL_PERIOD
    factors = [r / mean_raw for r in raw] if mean_raw > 1e-12 else [1.0] * SEASONAL_PERIOD

    weekday = factors[:5]
    weekend = factors[5:]
    weekend_level = sum(weekend) / len(weekend)
    holiday = [
        HOLIDAY_PROFILE["pre_holiday"] * weekend_level,
        HOLIDAY_PROFILE["holiday"] * weekend_level,
        HOLIDAY_PROFILE["post_holiday"] * weekend_level,
    ]
    return [
        _curve("weekday", weekday, base),
        _curve("weekend", weekend, base),
        _curve("holiday", holiday, base),
    ]
