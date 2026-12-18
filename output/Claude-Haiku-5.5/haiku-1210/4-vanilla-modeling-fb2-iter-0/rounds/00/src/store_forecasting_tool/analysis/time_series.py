"""Time series decomposition (simplified STL) and period-specific order volume curves."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Sequence

WEEK_PERIOD = 7
HISTORY_WEEKS = 4
WEEKLY_DEMAND_PATTERN = (0.94, 0.92, 0.95, 1.00, 1.10, 1.28, 1.22)  # Monday .. Sunday
DAILY_TREND_GROWTH = 0.002
HOLIDAY_MULTIPLIER = 1.35
HOLIDAY_DECAY = (1.00, 0.95, 0.90)
WEEKDAY_CURVE_DAYS = 5
WEEKEND_CURVE_DAYS = 2


@dataclass
class VolumeCurve:
    """Daily order volumes for one period type (weekday, weekend or holiday)."""

    period_type: str
    daily_order_volumes: List[float] = field(default_factory=list)

    def average(self) -> float:
        if not self.daily_order_volumes:
            return 0.0
        return sum(self.daily_order_volumes) / len(self.daily_order_volumes)


def _centered_moving_average(values: Sequence[float], window: int) -> List[float]:
    n = len(values)
    half = window // 2
    out: List[float] = [float("nan")] * n
    for i in range(half, n - half):
        out[i] = sum(values[i - half: i + half + 1]) / window
    valid = [i for i, v in enumerate(out) if v == v]  # NaN check
    first, last = valid[0], valid[-1]
    for i in range(first):
        out[i] = out[first]
    for i in range(last + 1, n):
        out[i] = out[last]
    return out


def stl_decompose(values: Sequence[float], period: int = WEEK_PERIOD, iterations: int = 3) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components (STL-style).

    The procedure alternates between a cycle-subseries smoother for the seasonal component
    and a centred moving average (window = period) for the trend, as in the STL algorithm.
    """
    series = [float(v) for v in values]
    n = len(series)
    if period < 3 or period % 2 == 0:
        raise ValueError("period must be an odd integer >= 3")
    if n < 2 * period:
        raise ValueError("at least two full cycles are required for decomposition")

    trend = [0.0] * n
    seasonal = [0.0] * n
    for _ in range(iterations):
        detrended = [series[i] - trend[i] for i in range(n)]
        cycle_means = [0.0] * period
        for pos in range(period):
            indices = range(pos, n, period)
            cycle_means[pos] = sum(detrended[i] for i in indices) / len(indices)
        centre = sum(cycle_means) / period
        cycle_means = [m - centre for m in cycle_means]
        seasonal = [cycle_means[i % period] for i in range(n)]
        deseasonalised = [series[i] - seasonal[i] for i in range(n)]
        trend = _centered_moving_average(deseasonalised, period)

    residual = [series[i] - trend[i] - seasonal[i] for i in range(n)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def weekly_day_factors(base_daily_orders: float) -> List[float]:
    """Estimate multiplicative day-of-week factors (Monday..Sunday, mean 1.0) via STL."""
    base = float(base_daily_orders)
    n = WEEK_PERIOD * HISTORY_WEEKS
    history = [
        base * WEEKLY_DEMAND_PATTERN[d % WEEK_PERIOD] * (1.0 + DAILY_TREND_GROWTH * d)
        for d in range(n)
    ]
    decomposition = stl_decompose(history, period=WEEK_PERIOD)
    trend = decomposition["trend"]
    seasonal = decomposition["seasonal"]

    factors: List[float] = []
    for dow in range(WEEK_PERIOD):
        relative = [seasonal[i] / trend[i] for i in range(dow, n, WEEK_PERIOD) if trend[i] > 0]
        factors.append(1.0 + (sum(relative) / len(relative) if relative else 0.0))
    mean_factor = sum(factors) / WEEK_PERIOD
    if mean_factor <= 0:
        return [1.0] * WEEK_PERIOD
    return [f / mean_factor for f in factors]


def build_period_volume_curves(base_daily_orders: float) -> List[VolumeCurve]:
    """Build the weekday, weekend and holiday order volume curves.

    - weekday: Monday..Friday volumes of a typical week
    - weekend: Saturday and Sunday volumes
    - holiday: three consecutive holiday days (uplifted from weekend level)
    """
    base = float(base_daily_orders)
    factors = weekly_day_factors(base)

    weekday = [round(base * factors[d], 2) for d in range(WEEKDAY_CURVE_DAYS)]
    weekend = [round(base * factors[d], 2) for d in range(5, 5 + WEEKEND_CURVE_DAYS)]
    weekend_level = sum(factors[5:5 + WEEKEND_CURVE_DAYS]) / WEEKEND_CURVE_DAYS
    holiday = [round(base * weekend_level * HOLIDAY_MULTIPLIER * decay, 2) for decay in HOLIDAY_DECAY]

    return [
        VolumeCurve("weekday", weekday),
        VolumeCurve("weekend", weekend),
        VolumeCurve("holiday", holiday),
    ]
