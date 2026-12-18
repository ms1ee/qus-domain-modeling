"""Pure-Python STL-style decomposition used for weekday/weekend/holiday curves."""
from __future__ import annotations

HOLIDAY_UPLIFT = 1.30
WEEKDAY_PATTERN = (0.90, 0.92, 0.95, 1.00, 1.12, 1.35, 1.28)  # Mon..Sun
HISTORY_WEEKS = 8
PERIOD = 7


def _mean(values) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def synthetic_history(level: float, weeks: int = HISTORY_WEEKS) -> list[float]:
    """Build a daily order history with a weekly cycle around ``level``."""
    pattern_mean = _mean(WEEKDAY_PATTERN)
    return [
        level * WEEKDAY_PATTERN[index % PERIOD] / pattern_mean
        for index in range(PERIOD * weeks)
    ]


def centered_moving_average(series: list[float], window: int) -> list[float]:
    """Centered moving average; near the edges the window shrinks symmetrically-available."""
    half = window // 2
    n = len(series)
    result = []
    for i in range(n):
        low = max(0, i - half)
        high = min(n, i + half + 1)
        segment = series[low:high]
        result.append(sum(segment) / len(segment))
    return result


def stl_decompose(series: list[float], period: int = PERIOD, iterations: int = 2) -> dict:
    """Simplified STL decomposition (iterative trend / seasonal extraction).

    Returns trend, seasonal, remainder (per point) and the centred seasonal
    profile for one period.
    """
    n = len(series)
    seasonal = [0.0] * n
    trend = list(series)
    cycle = [0.0] * period
    for _ in range(iterations):
        detrended_input = [series[i] - seasonal[i] for i in range(n)]
        trend = centered_moving_average(detrended_input, period)
        detrended = [series[i] - trend[i] for i in range(n)]
        cycle = []
        for phase in range(period):
            cycle.append(_mean(detrended[phase::period]))
        centre = _mean(cycle)
        cycle = [value - centre for value in cycle]
        seasonal = [cycle[i % period] for i in range(n)]
    remainder = [series[i] - trend[i] - seasonal[i] for i in range(n)]
    return {
        "trend": trend,
        "seasonal": seasonal,
        "remainder": remainder,
        "seasonal_profile": cycle,
    }


def build_weekly_profile(level: float) -> dict:
    """Decompose a synthetic history and derive day-type fluctuation curves.

    ``daily_profile`` lists the expected orders for Monday..Sunday; its mean
    equals ``level``. ``fluctuation_curves`` gives average daily orders for
    weekday, weekend and holiday periods.
    """
    history = synthetic_history(level)
    decomposition = stl_decompose(history, period=PERIOD)
    profile = decomposition["seasonal_profile"]
    level_estimate = _mean(history)
    daily_profile = [level_estimate + value for value in profile]
    weekday = _mean(daily_profile[:5])
    weekend = _mean(daily_profile[5:])
    holiday = level * HOLIDAY_UPLIFT
    return {
        "level": level_estimate,
        "daily_profile": daily_profile,
        "seasonal_component": profile,
        "fluctuation_curves": {
            "weekday": weekday,
            "weekend": weekend,
            "holiday": holiday,
        },
    }
