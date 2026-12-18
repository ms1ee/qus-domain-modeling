"""Time-series decomposition (STL-style) for weekday / weekend / holiday order curves.

The decomposition is a pure pandas implementation of the STL inner loop: an
iterated cycle-subseries smoother (median per weekday position) combined with a
centred moving-average trend. Holiday observations are excluded from the fit so
that they do not contaminate the trend, and are measured afterwards as the holiday
uplift relative to the fitted level.
"""

from __future__ import annotations

import pandas as pd

WEEKDAY_PROFILE = (0.92, 0.90, 0.95, 1.00, 1.08, 1.22, 1.13)  # Monday .. Sunday
HISTORY_WEEKS = 8
HOLIDAY_DAY_INDEXES = (5, 26, 47)
HOLIDAY_UPLIFT = 1.35
SEASONAL_PERIOD = 7


def build_history(base_orders: float, weeks: int = HISTORY_WEEKS) -> tuple[pd.Series, pd.Series]:
    """Build a synthetic daily order history from the base daily order volume.

    Returns (values, holiday_mask).
    """
    values: list[float] = []
    mask: list[bool] = []
    for index in range(weeks * SEASONAL_PERIOD):
        is_holiday = index in HOLIDAY_DAY_INDEXES
        value = base_orders * WEEKDAY_PROFILE[index % SEASONAL_PERIOD]
        if is_holiday:
            value *= HOLIDAY_UPLIFT
        values.append(value)
        mask.append(is_holiday)
    return pd.Series(values, dtype=float), pd.Series(mask, dtype=bool)


def stl_decompose(
    series: pd.Series,
    period: int = SEASONAL_PERIOD,
    iterations: int = 3,
    exclude: pd.Series | None = None,
) -> pd.DataFrame:
    """Additive STL-style decomposition into trend, seasonal and remainder components.

    exclude: optional boolean mask of observations to ignore while fitting
    (e.g. holidays).
    """
    y = pd.Series(series, dtype=float).reset_index(drop=True)
    n = len(y)
    if exclude is None:
        excluded = pd.Series(False, index=y.index)
    else:
        excluded = pd.Series(exclude).reset_index(drop=True).astype(bool)

    positions = pd.Series(range(n), index=y.index) % period
    fit = y.mask(excluded)
    trend = pd.Series(0.0, index=y.index)
    seasonal = pd.Series(0.0, index=y.index)

    for _ in range(iterations):
        detrended = fit - trend
        cycle = detrended.groupby(positions).median()
        cycle = cycle - cycle.mean()
        seasonal = positions.map(cycle).astype(float)
        deseasonalised = fit - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        trend = trend.bfill().ffill()

    remainder = y - trend - seasonal
    return pd.DataFrame(
        {"observed": y, "trend": trend, "seasonal": seasonal, "remainder": remainder}
    )


def build_period_curves(base_orders: float) -> dict:
    """Generate weekday / weekend / holiday order curves from the base daily volume.

    The weekly curve is normalised so that its mean equals the base daily volume.
    Returns a dictionary with keys: base_daily_orders, weekday, weekend, holiday,
    holiday_uplift, weekly_curve (Monday .. Sunday).
    """
    base = max(float(base_orders), 0.0)
    if base <= 0:
        return {
            "base_daily_orders": 0.0,
            "weekday": 0.0,
            "weekend": 0.0,
            "holiday": 0.0,
            "holiday_uplift": 1.0,
            "weekly_curve": [0.0] * SEASONAL_PERIOD,
        }

    history, holiday_mask = build_history(base)
    decomposition = stl_decompose(history, period=SEASONAL_PERIOD, exclude=holiday_mask)

    expected = decomposition["trend"] + decomposition["seasonal"]
    ratio = history / expected.where(expected > 0, other=float("nan"))
    holiday_ratio = float(ratio[holiday_mask].mean())
    regular_ratio = float(ratio[~holiday_mask].mean())
    uplift = holiday_ratio / regular_ratio if regular_ratio > 0 else 1.0

    raw_curve = [float(decomposition["seasonal"].iloc[i]) for i in range(SEASONAL_PERIOD)]
    level = float(decomposition["trend"].mean())
    factors = [(level + s) / level if level > 0 else 1.0 for s in raw_curve]
    mean_factor = sum(factors) / len(factors)
    curve = [f / mean_factor if mean_factor > 0 else 1.0 for f in factors]

    weekday = sum(curve[:5]) / 5.0 * base
    weekend = sum(curve[5:]) / 2.0 * base
    holiday = base * uplift

    return {
        "base_daily_orders": round(base, 4),
        "weekday": round(weekday, 4),
        "weekend": round(weekend, 4),
        "holiday": round(holiday, 4),
        "holiday_uplift": round(uplift, 4),
        "weekly_curve": [round(base * value, 4) for value in curve],
    }
