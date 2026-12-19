"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factors)
      -> in-store conversion (category match)
      -> order conversion (price sensitivity, platform subsidy)
"""

from __future__ import annotations

import math
from functools import lru_cache

import pandas as pd

from ..core.constants import (
    ANNUAL_TREND,
    BASE_ORDER_CONVERSION,
    BUSINESS_CIRCLE_EXPOSURE,
    CATEGORY_APPEAL,
    DEFAULT_CATEGORY_APPEAL,
    DEFAULT_EXPOSURE_FACTOR,
    HOLIDAY_MULTIPLIER,
    HOLIDAY_RANGES,
    PRICE_SENSITIVITY_COEFFICIENT,
    REFERENCE_PRICE,
    SEASONAL_PROFILE_YEAR,
    WEEKDAY_EFFECT,
    WOBBLE_AMPLITUDE,
)
from ..core.project_models import Project
from .time_series import stl_decompose


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(business_circle_type).strip().lower()
    return BUSINESS_CIRCLE_EXPOSURE.get(key, DEFAULT_EXPOSURE_FACTOR)


def category_match_score(categories: dict) -> float:
    """Weighted appeal of the category mix (1.0 = neutral)."""
    if not categories:
        return 1.0
    total = sum(max(0.0, float(ratio)) for ratio in categories.values())
    if total <= 0:
        return 1.0
    score = 0.0
    for name, ratio in categories.items():
        appeal = CATEGORY_APPEAL.get(str(name).strip().lower(), DEFAULT_CATEGORY_APPEAL)
        score += max(0.0, float(ratio)) * appeal
    return score / total


def effective_unit_price(project: Project) -> float:
    """Customer unit price after the platform subsidy is applied."""
    return project.avg_item_price * (1.0 - project.platform_subsidy_rate)


def _is_holiday(day: pd.Timestamp) -> bool:
    current = (day.month, day.day)
    return any(start <= current <= end for start, end in HOLIDAY_RANGES)


def _day_type(day: pd.Timestamp) -> str:
    if _is_holiday(day):
        return "holiday"
    return "weekend" if day.dayofweek >= 5 else "weekday"


@lru_cache(maxsize=1)
def _period_profile() -> tuple[dict, tuple]:
    """Build a synthetic daily history and extract period/weekly factors via STL.

    The ratio of observed values to the STL trend isolates the day-of-week,
    holiday and fluctuation effects.  Ratios are normalised so that their
    average over the year equals 1.0, so multiplying the average daily order
    volume by a factor gives the expected volume for that period type.
    """
    dates = pd.date_range(f"{SEASONAL_PROFILE_YEAR}-01-01", periods=365, freq="D")
    values = []
    for i, day in enumerate(dates):
        weekday_effect = WEEKDAY_EFFECT[day.dayofweek]
        holiday_effect = HOLIDAY_MULTIPLIER if _is_holiday(day) else 1.0
        trend = 1.0 + ANNUAL_TREND * i / 365.0
        wobble = 1.0 + WOBBLE_AMPLITUDE * math.sin(2.0 * math.pi * i / 30.4)
        values.append(weekday_effect * holiday_effect * trend * wobble)

    series = pd.Series(values, index=dates)
    decomposition = stl_decompose(series, period=7)
    ratio = decomposition["observed"] / decomposition["trend"]
    overall = float(ratio.mean())

    day_types = pd.Series([_day_type(d) for d in dates], index=dates)
    period_factors = {}
    for period_type in ("weekday", "weekend", "holiday"):
        mask = day_types == period_type
        mean_ratio = float(ratio[mask].mean()) if mask.any() else 1.0
        period_factors[period_type] = mean_ratio / overall

    weekly = ratio.groupby(dates.dayofweek).mean().reindex(range(7)).fillna(1.0)
    weekly_factors = tuple(float(v) / overall for v in weekly.values)
    return period_factors, weekly_factors


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and period-specific order volumes.

    Returned keys:
        exposure, category_match, in_store_conversion, price_index,
        effective_unit_price, order_conversion, subsidy_uplift,
        daily_orders, period_factors, period_orders (weekday/weekend/holiday),
        weekly_curve (list of 7 values, Monday..Sunday).
    """
    # Tier 1: exposure from location factors
    exposure = project.daily_customers * location_exposure_factor(project.business_circle_type)

    # Tier 2: in-store conversion from category match and category influence
    category_match = category_match_score(project.categories)
    in_store_conversion = _clamp(
        project.conversion_rate * category_match * project.category_influence_factor, 0.0, 1.0
    )

    # Tier 3: order conversion from price sensitivity, and subsidy-driven demand uplift
    unit_price = effective_unit_price(project)
    price_index = unit_price / REFERENCE_PRICE
    price_factor = 1.0 - PRICE_SENSITIVITY_COEFFICIENT * max(0.0, price_index - 1.0)
    order_conversion = _clamp(BASE_ORDER_CONVERSION * price_factor, 0.0, 1.0)
    subsidy_uplift = 1.0 + project.price_elasticity * project.platform_subsidy_rate

    daily_orders = exposure * in_store_conversion * order_conversion * subsidy_uplift

    period_factors, weekly_factors = _period_profile()
    period_orders = {name: daily_orders * factor for name, factor in period_factors.items()}
    weekly_curve = [daily_orders * factor for factor in weekly_factors]

    return {
        "exposure": exposure,
        "category_match": category_match,
        "in_store_conversion": in_store_conversion,
        "price_index": price_index,
        "effective_unit_price": unit_price,
        "order_conversion": order_conversion,
        "subsidy_uplift": subsidy_uplift,
        "daily_orders": daily_orders,
        "period_factors": dict(period_factors),
        "period_orders": period_orders,
        "weekly_curve": weekly_curve,
    }
