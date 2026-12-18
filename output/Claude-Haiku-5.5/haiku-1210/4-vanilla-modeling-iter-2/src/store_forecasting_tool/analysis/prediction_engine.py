"""Order volume forecasting engine.

Three-stage conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity to platform subsidies).

Weekday / weekend / holiday demand curves are produced with an STL-style
additive decomposition implemented with pandas only.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Tuple

import pandas as pd

from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
)

BASE_ORDER_CONVERSION_RATE = 0.90

LOCATION_FACTORS: Dict[str, float] = {
    "core commercial": 1.20,
    "transport hub": 1.25,
    "tourist": 1.15,
    "commercial": 1.10,
    "office": 1.10,
    "campus": 1.05,
    "residential": 0.95,
    "community": 0.90,
}
DEFAULT_LOCATION_FACTOR = 1.0

# Monday .. Sunday calendar pattern assumption.
WEEKLY_PATTERN: Tuple[float, ...] = (0.92, 0.90, 0.92, 0.96, 1.08, 1.22, 1.18)
HOLIDAY_UPLIFT = 1.35
# (start month, start day, end month, end day) of holiday windows in each year.
HOLIDAY_RANGES: Tuple[Tuple[int, int, int, int], ...] = (
    (1, 1, 1, 1),
    (2, 10, 2, 17),
    (5, 1, 5, 5),
    (10, 1, 10, 7),
)
CALENDAR_START = "2024-01-01"
CALENDAR_DAYS = 56
STL_PERIOD = 7
STL_ITERATIONS = 3
DEMAND_METHOD = (
    "STL-style additive decomposition (period=7, centred moving-average trend, "
    "cycle-subseries seasonal means)"
)


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = str(business_circle_type or "").strip().lower()
    for key, factor in LOCATION_FACTORS.items():
        if key in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match_score(categories: Mapping[str, float], influence: Mapping[str, float]) -> float:
    """Weighted category match score; 1.0 when all influence factors are 1.0."""
    total = sum(float(v) for v in categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(
        float(p) * float(influence.get(name, DEFAULT_CATEGORY_INFLUENCE))
        for name, p in categories.items()
    )
    return min(max(weighted / total, 0.1), 3.0)


def price_factor(subsidy_rate: float, elasticity: float) -> float:
    """Demand multiplier caused by a price reduction from platform subsidies.

    Price change = -subsidy_rate, demand change = elasticity * subsidy_rate.
    """
    return max(1.0 + float(elasticity) * float(subsidy_rate), 0.0)


def _is_holiday(ts: pd.Timestamp) -> bool:
    for m1, d1, m2, d2 in HOLIDAY_RANGES:
        start = pd.Timestamp(year=ts.year, month=m1, day=d1)
        end = pd.Timestamp(year=ts.year, month=m2, day=d2)
        if start <= ts <= end:
            return True
    return False


def stl_decompose(
    values: pd.Series,
    period: int = STL_PERIOD,
    iterations: int = STL_ITERATIONS,
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """Simplified STL decomposition: returns (trend, seasonal, residual).

    The loop alternates between estimating the seasonal component from
    cycle-subseries means and the trend from a centred moving average of the
    deseasonalised series.
    """
    n = len(values)
    if n < 2 * period:
        raise ValueError("Not enough observations for STL decomposition.")
    cycle_pos = pd.Series([i % period for i in range(n)], index=values.index)
    trend = pd.Series(0.0, index=values.index)
    seasonal = pd.Series(0.0, index=values.index)
    for _ in range(iterations):
        detrended = values - trend
        cycle_means = detrended.groupby(cycle_pos).mean()
        cycle_means = cycle_means - cycle_means.mean()
        seasonal = cycle_pos.map(cycle_means).astype(float)
        deseasonalised = values - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
    residual = values - trend - seasonal
    return trend, seasonal, residual


def build_demand_curves() -> Dict[str, Any]:
    """Build weekday / weekend / holiday demand multipliers via STL-style decomposition.

    The multipliers are normalised so that the weekly average equals 1.0.
    The holiday multiplier is the ratio of holiday volume to the fitted
    (trend + seasonal) volume.
    """
    dates = pd.date_range(CALENDAR_START, periods=CALENDAR_DAYS, freq="D")
    holiday_flags = pd.Series([_is_holiday(d) for d in dates], index=dates)
    weekend_flags = pd.Series([d.dayofweek >= 5 for d in dates], index=dates)

    values: List[float] = []
    for i, d in enumerate(dates):
        base = 100.0 * WEEKLY_PATTERN[d.dayofweek] * (1.0 + 0.002 * i)
        if holiday_flags.iloc[i]:
            base *= HOLIDAY_UPLIFT
        values.append(base)
    series = pd.Series(values, index=dates, name="orders_index")

    trend, seasonal, _ = stl_decompose(series)
    fitted = trend + seasonal
    overall = float(fitted.mean())

    weekday_raw = float(fitted[~weekend_flags].mean()) / overall
    weekend_raw = float(fitted[weekend_flags].mean()) / overall
    weekly_avg = (5.0 * weekday_raw + 2.0 * weekend_raw) / 7.0
    weekday = weekday_raw / weekly_avg
    weekend = weekend_raw / weekly_avg

    if holiday_flags.any():
        holiday = float((series[holiday_flags] / fitted[holiday_flags]).mean())
    else:
        holiday = HOLIDAY_UPLIFT

    return {
        "weekday": round(weekday, 4),
        "weekend": round(weekend, 4),
        "holiday": round(holiday, 4),
        "decomposition_method": DEMAND_METHOD,
    }


def predict_daily_orders(project: Any) -> dict:
    """Forecast average daily orders and customer unit price for a project."""
    subsidy_rate = float(getattr(project, "subsidy_rate", DEFAULT_SUBSIDY_RATE))
    elasticity = float(getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY))
    influence = dict(getattr(project, "category_influence", None) or {})

    exposure_factor = location_factor(project.business_circle_type)
    exposure = max(float(project.daily_customers), 0.0) * exposure_factor

    match = category_match_score(project.categories, influence)
    in_store_rate = min(max(float(project.conversion_rate), 0.0) * match, 1.0)

    p_factor = price_factor(subsidy_rate, elasticity)
    order_rate = min(BASE_ORDER_CONVERSION_RATE * p_factor, 1.0)

    orders = exposure * in_store_rate * order_rate
    customer_price = float(project.avg_item_price) * (1.0 - subsidy_rate)

    curves = build_demand_curves()
    demand_curves = []
    for period_type in ("weekday", "weekend", "holiday"):
        multiplier = float(curves[period_type])
        demand_curves.append(
            {
                "period_type": period_type,
                "multiplier": multiplier,
                "daily_orders": orders * multiplier,
                "decomposition_method": DEMAND_METHOD,
            }
        )

    conversion_stages = [
        {
            "name": "exposure",
            "rate": exposure_factor,
            "basis": f"business district type '{project.business_circle_type}' (location factor)",
        },
        {
            "name": "in_store_conversion",
            "rate": in_store_rate,
            "basis": "category match score weighted by category proportions and influence factors",
        },
        {
            "name": "order_conversion",
            "rate": order_rate,
            "basis": f"price sensitivity: subsidy {subsidy_rate:.1%}, elasticity {elasticity:.2f}",
        },
    ]

    return {
        "predicted_daily_orders": orders,
        "customer_unit_price": customer_price,
        "exposure": exposure,
        "location_factor": exposure_factor,
        "category_match": match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": elasticity,
        "price_factor": p_factor,
        "conversion_stages": conversion_stages,
        "demand_curves": demand_curves,
    }
