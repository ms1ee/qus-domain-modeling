"""Order volume forecasting engine.

Chain: exposure (location factors) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).
Weekly fluctuation curves come from an STL decomposition of a synthetic
8-week history shaped by the business circle type.
"""

from __future__ import annotations

import math

import pandas as pd

from ..core.project_models import Project
from .stl import stl_decompose

LOCATION_EXPOSURE_FACTORS = {
    "commercial": 1.10,
    "office": 1.05,
    "university": 1.05,
    "residential": 0.95,
    "tourist": 1.15,
    "mixed": 1.00,
    "transport_hub": 1.12,
}
TIER1_CITIES = {"beijing", "shanghai", "guangzhou", "shenzhen", "北京", "上海", "广州", "深圳"}
TIER1_EXPOSURE_BONUS = 1.10
BASE_ORDER_CONVERSION = 0.85
NO_CATEGORY_DATA_MATCH = 0.80
SINGLE_CATEGORY_MATCH = 0.70
HOLIDAY_UPLIFT = 1.20
HISTORY_WEEKS = 8
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# (weekday factor, weekend factor) used to build the synthetic history
WEEKDAY_WEEKEND_PATTERNS = {
    "commercial": (1.08, 0.92),
    "office": (1.12, 0.80),
    "university": (1.05, 0.90),
    "residential": (0.95, 1.10),
    "tourist": (0.90, 1.20),
    "mixed": (1.00, 1.00),
    "transport_hub": (1.05, 0.95),
}


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def exposure_prediction(project: Project) -> float:
    """Expected passing exposure per day, adjusted by location factors."""
    factor = LOCATION_EXPOSURE_FACTORS.get(project.business_circle_type.strip().lower(), 1.0)
    if project.city.strip().lower() in TIER1_CITIES:
        factor *= TIER1_EXPOSURE_BONUS
    return max(0.0, float(project.daily_customers)) * factor


def category_match_score(categories: dict[str, float]) -> float:
    """Category match in [0.7, 1.0] based on how diversified the category mix is."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    if not values:
        return NO_CATEGORY_DATA_MATCH
    total = sum(values)
    shares = [v / total for v in values]
    n = len(shares)
    if n == 1:
        return SINGLE_CATEGORY_MATCH
    simpson = 1.0 - sum(s * s for s in shares)
    normalized = simpson / (1.0 - 1.0 / n)
    return SINGLE_CATEGORY_MATCH + (1.0 - SINGLE_CATEGORY_MATCH) * normalized


def subsidy_demand_multiplier(project: Project) -> float:
    """Constant-elasticity demand multiplier: (1 - subsidy) ** (-elasticity)."""
    subsidy = _clip(float(project.platform_subsidy_rate), 0.0, 0.95)
    price_ratio = max(1.0 - subsidy, 1e-6)
    return price_ratio ** (-float(project.price_elasticity))


def _synthetic_history(business_circle_type: str) -> pd.Series:
    weekday_factor, weekend_factor = WEEKDAY_WEEKEND_PATTERNS.get(
        business_circle_type.strip().lower(), (1.0, 1.0)
    )
    dates = pd.date_range("2024-01-01", periods=HISTORY_WEEKS * 7, freq="D")  # a Monday
    values = []
    for i, day in enumerate(dates):
        base = weekday_factor if day.dayofweek < 5 else weekend_factor
        wobble = 1.0 + 0.03 * math.sin(2.0 * math.pi * i / 11.0)
        values.append(100.0 * base * wobble)
    return pd.Series(values, index=dates, name="orders")


def build_weekly_profile(business_circle_type: str) -> list[float]:
    """Return 7 multiplicative day-of-week factors (Mon..Sun) with mean 1.0."""
    history = _synthetic_history(business_circle_type)
    components = stl_decompose(history.reset_index(drop=True), period=7)
    keys = pd.Series(history.index.dayofweek, index=components.index)
    seasonal_by_dow = components["seasonal"].groupby(keys).mean()
    level = float(history.mean())
    profile = [(level + float(seasonal_by_dow.loc[d])) / level for d in range(7)]
    mean = sum(profile) / 7.0
    return [p / mean for p in profile]


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and fluctuation curves for a project."""
    exposure = exposure_prediction(project)
    category_match = category_match_score(project.categories)
    in_store_conversion = _clip(
        float(project.conversion_rate) * category_match * float(project.category_influence_factor),
        0.0,
        1.0,
    )
    subsidy_multiplier = subsidy_demand_multiplier(project)
    order_conversion = _clip(BASE_ORDER_CONVERSION * subsidy_multiplier, 0.0, 1.0)
    predicted_daily_orders = exposure * in_store_conversion * order_conversion

    profile = build_weekly_profile(project.business_circle_type)
    weekly_orders = [predicted_daily_orders * p for p in profile]
    weekday_avg = sum(weekly_orders[:5]) / 5.0
    weekend_avg = sum(weekly_orders[5:]) / 2.0
    holiday_avg = weekend_avg * HOLIDAY_UPLIFT

    return {
        "exposure": exposure,
        "category_match": category_match,
        "in_store_conversion": in_store_conversion,
        "subsidy_demand_multiplier": subsidy_multiplier,
        "order_conversion": order_conversion,
        "customer_unit_price": project.customer_unit_price(),
        "predicted_daily_orders": predicted_daily_orders,
        "weekly_order_profile": dict(zip(DAY_NAMES, weekly_orders)),
        "period_orders": {
            "weekday": weekday_avg,
            "weekend": weekend_avg,
            "holiday": holiday_avg,
        },
        "decomposition_method": "STL (simplified seasonal-trend decomposition)",
    }
