"""Order volume forecasting engine.

Three-tier conversion chain:
    1. exposure      = daily customers x location factor (business district type)
    2. in-store rate = base conversion x category match (category diversity and
                       the category influence factor)
    3. order rate    = base order conversion x price-elasticity demand multiplier
                       (platform subsidy lowers the customer unit price; a constant
                       elasticity model gives demand = (1 - subsidy) ** (-elasticity))

Fluctuation curves are produced with an STL-style decomposition (trend, weekly
seasonality, residual) performed on a synthetic one-year daily shape that contains
weekday/weekend patterns and public-holiday effects. The decomposition uses a
robust (bisquare-weighted) seasonal estimate and a centred rolling-median trend.
"""

from __future__ import annotations

import math
from datetime import date
from typing import TYPE_CHECKING, Dict, List

import pandas as pd

if TYPE_CHECKING:
    from ..core.project_models import Project

LOCATION_FACTORS: Dict[str, float] = {
    "core commercial": 1.30,
    "transport hub": 1.25,
    "office": 1.15,
    "tourist": 1.10,
    "campus": 1.00,
    "residential": 0.90,
    "other": 1.00,
}
DEFAULT_LOCATION_FACTOR = 1.0
BASE_ORDER_CONVERSION = 0.85
CATEGORY_BASE_MATCH = 0.6
CATEGORY_DIVERSITY_WEIGHT = 0.4

# Relative weekday pattern, Monday..Sunday (restaurants peak at weekends).
DOW_PATTERN = (0.90, 0.92, 0.95, 1.00, 1.12, 1.22, 1.09)
HOLIDAY_MULTIPLIER = 1.25
# (start (month, day), end (month, day)) inclusive public-holiday windows.
HOLIDAY_RANGES = (
    ((1, 1), (1, 1)),
    ((2, 10), (2, 17)),
    ((4, 4), (4, 6)),
    ((5, 1), (5, 5)),
    ((6, 10), (6, 10)),
    ((9, 15), (9, 17)),
    ((10, 1), (10, 7)),
)
HISTORY_START = date(2024, 1, 1)  # a Monday
HISTORY_DAYS = 364
STL_PERIOD = 7
ROBUST_ITERATIONS = 2


def location_factor_for(business_circle_type: str) -> float:
    key = str(business_circle_type).strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def category_diversity(categories: Dict[str, float]) -> float:
    """Normalised Shannon entropy of the category mix (0 = single category, 1 = even)."""
    ratios = [float(r) for r in categories.values() if float(r) > 0]
    if len(ratios) <= 1:
        return 0.0
    total = sum(ratios)
    entropy = -sum((r / total) * math.log(r / total) for r in ratios)
    return entropy / math.log(len(ratios))


def is_holiday(day: date) -> bool:
    for (start_m, start_d), (end_m, end_d) in HOLIDAY_RANGES:
        start = date(day.year, start_m, start_d)
        end = date(day.year, end_m, end_d)
        if start <= day <= end:
            return True
    return False


def build_order_history() -> pd.Series:
    """Synthetic one-year relative daily order shape (level 1.0 before forecasting)."""
    index = pd.date_range(start=HISTORY_START, periods=HISTORY_DAYS, freq="D")
    values: List[float] = []
    for i, ts in enumerate(index):
        value = DOW_PATTERN[ts.dayofweek]
        if is_holiday(ts.date()):
            value *= HOLIDAY_MULTIPLIER
        value *= 1.0 + 0.0002 * i                       # slow organic growth
        value *= 1.0 + 0.02 * math.sin(0.7 * i) + 0.01 * math.cos(1.3 * i)
        values.append(value)
    return pd.Series(values, index=index, name="relative_orders")


def decompose_series(
    series: pd.Series,
    period: int = STL_PERIOD,
    robust_iterations: int = ROBUST_ITERATIONS,
) -> Dict[str, object]:
    """STL-style multiplicative decomposition with robust weighting.

    Returns trend, seasonal factors per weekday (Mon=0..Sun=6), residuals,
    the holiday effect (holiday residual mean / normal residual mean) and the
    residual standard deviation.
    """
    day_of_week = pd.Series(series.index.dayofweek, index=series.index)
    holiday_mask = pd.Series([is_holiday(ts.date()) for ts in series.index], index=series.index, dtype=bool)

    trend = series.rolling(window=period, center=True, min_periods=1).median()
    weights = pd.Series(1.0, index=series.index)
    seasonal_by_dow = pd.Series(1.0, index=range(7))
    residual = series / trend

    for _ in range(robust_iterations + 1):
        detrended = series / trend
        weighted_sum = (detrended * weights).groupby(day_of_week).sum()
        weight_totals = weights.groupby(day_of_week).sum()
        seasonal_by_dow = weighted_sum / weight_totals
        seasonal_by_dow = seasonal_by_dow / seasonal_by_dow.mean()
        seasonal = day_of_week.map(seasonal_by_dow).astype(float)
        residual = series / (trend * seasonal)

        spread = max(float(residual.sub(1.0).abs().median()) * 6.0, 1e-9)
        u = residual.sub(1.0).abs() / spread
        weights = ((1.0 - u ** 2) ** 2).where(u < 1.0, 0.0).clip(lower=0.1)
        trend = (series / seasonal).rolling(window=period, center=True, min_periods=1).median()

    if holiday_mask.any() and (~holiday_mask).any():
        holiday_effect = float(residual[holiday_mask].mean() / residual[~holiday_mask].mean())
    else:
        holiday_effect = 1.0

    return {
        "trend": trend,
        "seasonal_by_dow": seasonal_by_dow.sort_index(),
        "residual": residual,
        "holiday_effect": holiday_effect,
        "residual_std": float(residual.std()),
    }


def build_fluctuation_profile(base_daily_orders: float) -> Dict[str, object]:
    """Order volume fluctuation curves for weekdays, weekends and holidays."""
    decomposition = decompose_series(build_order_history())
    seasonal: pd.Series = decomposition["seasonal_by_dow"]  # type: ignore[assignment]

    weekday_factor = float(seasonal[[0, 1, 2, 3, 4]].mean())
    weekend_factor = float(seasonal[[5, 6]].mean())
    holiday_factor = float(decomposition["holiday_effect"])  # type: ignore[arg-type]

    base = float(base_daily_orders)
    return {
        "period_factors": {
            "weekday": weekday_factor,
            "weekend": weekend_factor,
            "holiday": holiday_factor,
        },
        "period_orders": {
            "weekday": base * weekday_factor,
            "weekend": base * weekend_factor,
            "holiday": base * holiday_factor,
        },
        "weekly_profile": [base * float(seasonal[d]) for d in range(7)],
        "seasonal_by_weekday": [float(seasonal[d]) for d in range(7)],
        "decomposition_residual_std": float(decomposition["residual_std"]),  # type: ignore[arg-type]
    }


def predict_daily_orders(project: "Project") -> Dict[str, object]:
    """Forecast average daily orders and fluctuation curves for a project."""
    location_factor = location_factor_for(project.business_circle_type)
    exposure = max(float(project.daily_customers), 0.0) * location_factor

    diversity = category_diversity(project.categories)
    influence = float(project.category_influence_factor)
    category_match = (CATEGORY_BASE_MATCH + CATEGORY_DIVERSITY_WEIGHT * diversity) * influence
    in_store_rate = min(1.0, max(float(project.conversion_rate), 0.0) * category_match)

    subsidy = float(project.platform_subsidy_rate)
    price = float(project.avg_item_price)
    customer_unit_price = price * (1.0 - subsidy)
    price_ratio = customer_unit_price / price
    elasticity = float(project.price_elasticity)
    demand_multiplier = price_ratio ** (-elasticity)
    order_conversion = min(1.0, BASE_ORDER_CONVERSION * demand_multiplier)

    daily_orders = exposure * in_store_rate * order_conversion
    profile = build_fluctuation_profile(daily_orders)

    result: Dict[str, object] = {
        "exposure_count": exposure,
        "location_factor": location_factor,
        "category_diversity": diversity,
        "category_influence_factor": influence,
        "category_match": category_match,
        "in_store_conversion_rate": in_store_rate,
        "customer_unit_price": customer_unit_price,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "demand_multiplier": demand_multiplier,
        "order_conversion_rate": order_conversion,
        "daily_orders": daily_orders,
    }
    result.update(profile)
    return result
