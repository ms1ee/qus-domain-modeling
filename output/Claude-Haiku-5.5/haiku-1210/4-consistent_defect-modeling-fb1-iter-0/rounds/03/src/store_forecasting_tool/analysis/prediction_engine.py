"""Order volume forecasting.

Forecast chain:
    exposure (daily passing customers x location factor)
      -> in-store conversion (conversion rate x category match x category influence factor)
      -> order conversion (base rate adjusted by platform-subsidy price elasticity)
    predicted daily orders = exposure x in-store conversion x order conversion

Weekday / weekend / holiday fluctuation curves are produced by an STL-style seasonal-trend
decomposition implemented with pandas (rolling trend + weekly seasonal component + residual).
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from ..config import (
    BASE_ORDER_CONVERSION,
    BUSINESS_CIRCLE_FACTORS,
    MAX_ORDER_CONVERSION,
)

WEEKDAY_WEIGHTS = (0.90, 0.92, 0.95, 0.97, 1.08, 1.25, 1.13)  # Monday .. Sunday
HOLIDAY_UPLIFT = 1.30
IDEAL_CATEGORY_DIVERSITY = 0.60

HOLIDAY_RANGES = (
    ("01-01", "01-01"),
    ("02-10", "02-17"),
    ("04-04", "04-06"),
    ("05-01", "05-05"),
    ("06-10", "06-10"),
    ("09-15", "09-17"),
    ("10-01", "10-07"),
    ("12-25", "12-25"),
)

SERIES_START = "2024-01-01"
SERIES_END = "2024-12-31"

HOLIDAY_DATES = frozenset(
    day.date()
    for start, end in HOLIDAY_RANGES
    for day in pd.date_range(f"2024-{start}", f"2024-{end}", freq="D")
)


def business_circle_factor(business_circle_type: str) -> float:
    """Location factor for the business district type (1.0 when unknown)."""
    return BUSINESS_CIRCLE_FACTORS.get(str(business_circle_type).strip().lower(), 1.0)


def category_match_factor(categories: dict) -> float:
    """Category match factor based on the Simpson diversity of the category mix.

    A balanced multi-category menu (diversity near the ideal value) scores 1.0; a
    single-category menu is penalised, bounded to [0.8, 1.0].
    """
    values = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(values)
    if total <= 0:
        return 0.8
    shares = [v / total for v in values]
    diversity = 1.0 - sum(s * s for s in shares)
    factor = 1.0 - 0.5 * abs(diversity - IDEAL_CATEGORY_DIVERSITY)
    return min(1.0, max(0.8, factor))


def decompose_stl_style(series: pd.Series) -> pd.DataFrame:
    """STL-style additive decomposition with a weekly (period 7) seasonal component."""
    trend = series.rolling(window=7, center=True, min_periods=1).mean()
    detrended = series - trend
    dow = pd.Series(series.index.dayofweek, index=series.index)
    seasonal_means = detrended.groupby(dow).mean()
    seasonal_means = seasonal_means - seasonal_means.mean()
    seasonal = dow.map(seasonal_means.to_dict()).astype(float)
    residual = series - trend - seasonal
    return pd.DataFrame(
        {"observed": series, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def _ratio(part: pd.Series, overall: float) -> float:
    if part.empty or overall <= 0:
        return 1.0
    return round(float(part.mean()) / overall, 4)


def build_demand_patterns(base_orders: float) -> tuple[list[dict], list[float]]:
    """Build weekday / weekend / holiday fluctuation factors (1.0 = average demand).

    Returns (demand_patterns, weekly_curve) where weekly_curve holds the Monday..Sunday
    fitted demand relative to the average.
    """
    index = pd.date_range(SERIES_START, SERIES_END, freq="D")
    dow = pd.Series(index.dayofweek, index=index)
    holiday = pd.Series([day.date() in HOLIDAY_DATES for day in index], index=index)

    weekday_factor = dow.map(lambda d: WEEKDAY_WEIGHTS[int(d)]).astype(float)
    holiday_factor = holiday.map({True: HOLIDAY_UPLIFT, False: 1.0}).astype(float)
    series = float(base_orders) * weekday_factor * holiday_factor

    overall = float(series.mean())
    decomposition = decompose_stl_style(series)

    weekday_mask = (dow < 5) & ~holiday
    weekend_mask = (dow >= 5) & ~holiday
    patterns = [
        {"period_type": "weekday", "fluctuation_value": _ratio(series[weekday_mask], overall)},
        {"period_type": "weekend", "fluctuation_value": _ratio(series[weekend_mask], overall)},
        {"period_type": "holiday", "fluctuation_value": _ratio(series[holiday], overall)},
    ]

    fitted = decomposition["trend"] + decomposition["seasonal"]
    weekly_curve: list[float] = []
    for day_number in range(7):
        part = fitted[dow == day_number]
        if overall > 0 and not part.empty:
            weekly_curve.append(round(float(part.mean()) / overall, 4))
        else:
            weekly_curve.append(1.0)
    return patterns, weekly_curve


def predict_daily_orders(project) -> dict:
    """Forecast average daily orders and the supporting conversion-chain values."""
    location_factor = business_circle_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * location_factor

    category_match = category_match_factor(project.categories)
    category_effect = category_match * float(project.category_influence_factor)
    in_store_rate = min(1.0, max(0.0, float(project.conversion_rate) * category_effect))

    subsidy_rate = float(project.platform_subsidy_rate)
    elasticity = float(project.price_elasticity_coefficient)
    subsidized_price = float(project.avg_item_price) * (1.0 - subsidy_rate)
    order_rate = min(
        MAX_ORDER_CONVERSION,
        BASE_ORDER_CONVERSION * (1.0 + elasticity * subsidy_rate),
    )

    predicted_orders = exposure * in_store_rate * order_rate
    demand_patterns, weekly_curve = build_demand_patterns(predicted_orders)

    return {
        "exposure_rate": location_factor,
        "exposure": exposure,
        "category_match_factor": category_match,
        "category_influence_factor": float(project.category_influence_factor),
        "in_store_conversion_rate": in_store_rate,
        "platform_subsidy_rate": subsidy_rate,
        "price_elasticity_coefficient": elasticity,
        "order_conversion_rate": order_rate,
        "subsidized_unit_price": subsidized_price,
        "predicted_daily_orders": predicted_orders,
        "demand_patterns": demand_patterns,
        "weekly_curve": weekly_curve,
    }
