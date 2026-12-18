"""Three-tier order volume forecasting with an STL-style fluctuation decomposition.

Forecast chain:
  exposure (location factor)  ->  in-store conversion (category match)
  -> order conversion (price sensitivity with platform subsidy)
"""

from __future__ import annotations

import math

import pandas as pd

from ..core.project_models import Project

DEFAULT_LOCATION_FACTOR = 1.0
LOCATION_FACTORS = {
    "transport": 1.25,
    "cbd": 1.20,
    "commercial": 1.10,
    "university": 1.05,
    "residential": 0.90,
    "scenic": 0.85,
    "industrial": 0.70,
}
REFERENCE_PRICE = 35.0
BASE_ORDER_CONVERSION = 0.65
HOLIDAY_WINDOW_DAYS = 3
HOLIDAY_CYCLE_DAYS = 28
SIMULATION_DAYS = 56
SIMULATION_START = "2024-01-01"
WEEKDAY_PATTERN = {0: 0.92, 1: 0.90, 2: 0.92, 3: 0.95, 4: 1.08, 5: 1.22, 6: 1.18}
HOLIDAY_MULTIPLIER = 1.35


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = business_circle_type.strip().lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in key:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match_score(categories: dict) -> float:
    """In-store conversion multiplier in [0.85, 1.15] based on category diversity."""
    ratios = [max(0.0, float(v)) for v in categories.values()]
    total = sum(ratios)
    if total <= 0:
        return 0.85
    shares = [r / total for r in ratios]
    n = len(shares)
    if n <= 1:
        diversity = 0.0
    else:
        hhi = sum(s * s for s in shares)
        diversity = min(1.0, max(0.0, (1.0 - hhi) / (1.0 - 1.0 / n)))
    return 0.85 + 0.30 * diversity


def subsidy_uplift(subsidy_rate: float, price_elasticity: float) -> float:
    """Demand uplift from a platform subsidy that lowers the unit price by subsidy_rate."""
    return 1.0 + price_elasticity * subsidy_rate


def order_conversion_rate(effective_price: float, uplift: float) -> float:
    """Order conversion rate reflecting price sensitivity and subsidy uplift."""
    price_index = effective_price / REFERENCE_PRICE
    price_penalty = min(1.0, max(0.7, 1.0 - 0.15 * max(0.0, price_index - 1.0)))
    return min(0.95, max(0.05, BASE_ORDER_CONVERSION * uplift * price_penalty))


def _simulate_daily_orders(base_orders: float) -> pd.Series:
    dates = pd.date_range(SIMULATION_START, periods=SIMULATION_DAYS, freq="D")
    holiday = pd.Series(
        [(i % HOLIDAY_CYCLE_DAYS) < HOLIDAY_WINDOW_DAYS for i in range(SIMULATION_DAYS)],
        index=dates,
    )
    values = []
    for i, date in enumerate(dates):
        factor = WEEKDAY_PATTERN[date.dayofweek]
        if holiday.iloc[i]:
            factor *= HOLIDAY_MULTIPLIER
        wave = 1.0 + 0.03 * math.sin(2.0 * math.pi * i / 14.0)
        values.append(base_orders * factor * wave)
    return pd.Series(values, index=dates, dtype=float)


def _decompose_fluctuation(base_orders: float) -> dict:
    """Simplified STL-style decomposition (trend + day-of-week seasonal + holiday residual).

    The trend is a centered 7-day moving average computed on non-holiday days, the seasonal
    component is the average day-of-week ratio normalised to mean 1, and the holiday effect
    is the average residual on holiday days.
    """
    if base_orders <= 0:
        return {
            "fluctuation_factors": {"weekday": 1.0, "weekend": 1.0, "holiday": 1.0},
            "fluctuation_curve": {"weekday": 0.0, "weekend": 0.0, "holiday": 0.0},
            "weekly_profile": [0.0] * 7,
            "simulated_daily_orders": [0.0] * SIMULATION_DAYS,
        }

    series = _simulate_daily_orders(base_orders)
    dates = series.index
    holiday = pd.Series(
        [(i % HOLIDAY_CYCLE_DAYS) < HOLIDAY_WINDOW_DAYS for i in range(SIMULATION_DAYS)],
        index=dates,
    )
    normal = ~holiday
    dow = pd.Series(dates.dayofweek, index=dates)

    trend = series.where(normal).rolling(window=7, center=True, min_periods=3).mean()
    trend = trend.bfill().ffill()
    ratio = series / trend

    seasonal_raw = ratio[normal].groupby(dow[normal]).mean()
    seasonal = seasonal_raw / seasonal_raw.mean()

    seasonal_map = dow.map(seasonal).astype(float)
    residual = ratio / seasonal_map
    holiday_effect = float(residual[holiday].mean())

    weekday_factor = float(seasonal.loc[[0, 1, 2, 3, 4]].mean())
    weekend_factor = float(seasonal.loc[[5, 6]].mean())

    return {
        "fluctuation_factors": {
            "weekday": weekday_factor,
            "weekend": weekend_factor,
            "holiday": holiday_effect,
        },
        "fluctuation_curve": {
            "weekday": base_orders * weekday_factor,
            "weekend": base_orders * weekend_factor,
            "holiday": base_orders * holiday_effect,
        },
        "weekly_profile": [float(base_orders * seasonal[d]) for d in range(7)],
        "simulated_daily_orders": [float(v) for v in series.tolist()],
    }


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders through the three-tier conversion chain."""
    factor = location_factor(project.business_circle_type)
    exposure = project.daily_customers * factor
    match = category_match_score(project.categories)
    in_store = exposure * project.conversion_rate * match * project.category_influence_factor

    effective_price = project.avg_item_price * (1.0 - project.platform_subsidy_rate)
    uplift = subsidy_uplift(project.platform_subsidy_rate, project.price_elasticity)
    order_conv = order_conversion_rate(effective_price, uplift)

    predicted = in_store * order_conv
    fluctuation = _decompose_fluctuation(predicted)

    result = {
        "project_name": project.name,
        "location_factor": factor,
        "exposure_daily": exposure,
        "category_match": match,
        "category_influence_factor": project.category_influence_factor,
        "in_store_customers": in_store,
        "in_store_conversion_rate": project.conversion_rate,
        "order_conversion_rate": order_conv,
        "subsidy_rate": project.platform_subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "subsidy_uplift": uplift,
        "list_price": project.avg_item_price,
        "effective_price": effective_price,
        "predicted_daily_orders": predicted,
    }
    result.update(fluctuation)
    return result
