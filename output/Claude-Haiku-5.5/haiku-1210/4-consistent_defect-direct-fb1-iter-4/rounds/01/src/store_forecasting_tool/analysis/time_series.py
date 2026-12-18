"""STL-style seasonal decomposition for weekday / weekend / holiday curves.

The statsmodels package is not available, so this module implements a compact
decomposition that follows the STL idea: an iterated inner loop that
(1) estimates the trend with a centred moving average over one seasonal
period (plus a low-pass smoothing pass), and (2) estimates the seasonal
component as a robust (median-based) average per position in the cycle.

The module fits its factors on a deterministic synthetic order history that
reflects typical restaurant demand (weekend peaks, holiday uplift), so the
resulting curves are reproducible.
"""

from __future__ import annotations

import functools
import random
from datetime import date, timedelta

import pandas as pd


PERIOD: int = 7
INNER_ITERATIONS: int = 3
HISTORY_WEEKS: int = 12
HISTORY_SEED: int = 20240101
HISTORY_START: date = date(2024, 1, 1)  # a Monday
TRUE_WEEKLY_PATTERN: tuple[float, ...] = (0.88, 0.90, 0.94, 1.00, 1.12, 1.28, 1.18)
HOLIDAY_UPLIFT: float = 1.35
HOLIDAY_CYCLE: int = 28
HOLIDAY_OFFSETS: tuple[int, ...] = (21, 22, 23)
NOISE_SD: float = 0.04
BASE_HISTORY_ORDERS: float = 100.0


def generate_synthetic_history(
    weeks: int = HISTORY_WEEKS, seed: int = HISTORY_SEED
) -> pd.DataFrame:
    """Create a deterministic daily order history with weekday and holiday effects."""
    rng = random.Random(seed)
    records = []
    for index in range(weeks * 7):
        day = HISTORY_START + timedelta(days=index)
        weekday = day.weekday()
        is_holiday = (index % HOLIDAY_CYCLE) in HOLIDAY_OFFSETS
        level = BASE_HISTORY_ORDERS * TRUE_WEEKLY_PATTERN[weekday]
        if is_holiday:
            level *= HOLIDAY_UPLIFT
        noise = rng.gauss(1.0, NOISE_SD)
        records.append(
            {
                "date": pd.Timestamp(day),
                "orders": level * noise,
                "weekday": weekday,
                "is_holiday": is_holiday,
            }
        )
    return pd.DataFrame(records).set_index("date")


def stl_decompose(
    values: pd.Series,
    cycle: pd.Series,
    period: int = PERIOD,
    inner_iterations: int = INNER_ITERATIONS,
) -> pd.DataFrame:
    """STL-style additive decomposition.

    Args:
        values: observed series.
        cycle: integer position of each observation within the seasonal cycle.
        period: length of the seasonal cycle used for trend smoothing.
        inner_iterations: number of inner-loop refinements.

    Returns:
        DataFrame with columns ``trend``, ``seasonal`` and ``resid``, indexed
        like ``values``.
    """
    original_index = pd.Series(values).index
    y = pd.Series(values, dtype=float).reset_index(drop=True)
    positions = pd.Series(cycle).reset_index(drop=True).astype(int)

    trend = y.rolling(period, center=True, min_periods=1).mean()
    seasonal = pd.Series(0.0, index=y.index)
    for _ in range(inner_iterations):
        detrended = y - trend
        cycle_effect = detrended.groupby(positions).median()
        cycle_effect = cycle_effect - cycle_effect.mean()
        seasonal = positions.map(cycle_effect).astype(float)
        deseasonal = y - seasonal
        trend = deseasonal.rolling(period, center=True, min_periods=1).mean()
        trend = trend.rolling(3, center=True, min_periods=1).mean()
    residual = y - trend - seasonal

    return pd.DataFrame(
        {
            "trend": trend.to_numpy(),
            "seasonal": seasonal.to_numpy(),
            "resid": residual.to_numpy(),
        },
        index=original_index,
    )


@functools.lru_cache(maxsize=1)
def _fit_factors() -> tuple[tuple[float, ...], float, float, float]:
    """Fit weekly profile and period factors from the synthetic history.

    Returns (weekly_profile Mon..Sun, weekday_factor, weekend_factor, holiday_factor).
    """
    history = generate_synthetic_history()
    orders = history["orders"]
    cycle = history["weekday"]
    decomposition = stl_decompose(orders, cycle)

    level = float(decomposition["trend"].mean())
    seasonal_by_day = decomposition.groupby(cycle)["seasonal"].mean()
    raw_profile = [
        (level + float(seasonal_by_day.get(day, 0.0))) / level for day in range(7)
    ]
    mean_profile = sum(raw_profile) / 7.0
    profile = tuple(value / mean_profile for value in raw_profile)

    expected = decomposition["trend"] + decomposition["seasonal"]
    holiday_mask = history["is_holiday"].astype(bool)
    holiday_ratio = float((orders[holiday_mask] / expected[holiday_mask]).median())

    weekday_factor = sum(profile[:5]) / 5.0
    weekend_factor = sum(profile[5:]) / 2.0
    return profile, weekday_factor, weekend_factor, holiday_ratio


def get_period_factors() -> dict[str, float]:
    """Return the fitted multiplicative factors for weekday, weekend and holiday."""
    _, weekday, weekend, holiday = _fit_factors()
    return {"weekday": weekday, "weekend": weekend, "holiday": holiday}


def build_order_fluctuation_curves(base_orders: float) -> dict:
    """Build daily order curves for weekdays, weekends and holidays.

    Returns a dict with ``period_curves`` (weekday/weekend/holiday daily orders)
    and ``weekly_profile`` (Monday..Sunday daily orders).
    """
    profile, weekday, weekend, holiday = _fit_factors()
    base = float(base_orders)
    return {
        "period_curves": {
            "weekday": base * weekday,
            "weekend": base * weekend,
            "holiday": base * holiday,
        },
        "weekly_profile": [base * value for value in profile],
    }
