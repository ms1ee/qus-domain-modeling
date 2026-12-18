"""Three-tier order volume forecasting engine with STL-based time period curves.

Conversion chain:
    exposure (daily customers x location factor)
      -> in-store conversion (conversion rate x category match x category influence)
      -> order conversion (base order conversion x (1 + elasticity x subsidy rate))
    base daily orders are then shaped into weekday / weekend / holiday curves
    using a seasonal-trend decomposition of a simulated 8-week history.
"""

from __future__ import annotations

import math
from statistics import mean
from typing import Any

from ..core.project_models import Project, normalize_key
from .time_series import stl_decompose

BASE_ORDER_CONVERSION = 0.70
HISTORY_WEEKS = 8
HOLIDAY_CYCLE_DAYS = 28
HOLIDAY_DAY_OFFSETS = (7, 8, 9)
DEFAULT_HOLIDAY_MULTIPLIER = 1.30
WEEK_PATTERN = (0.92, 0.92, 0.95, 1.00, 1.12, 1.25, 1.18)  # Mon..Sun
WEEKDAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

LOCATION_FACTORS = {
    "commercial": 1.15,
    "office": 1.10,
    "residential": 0.95,
    "university": 1.05,
    "tourist": 1.20,
    "transport_hub": 1.25,
    "community": 0.90,
}

WEEKEND_BOOST = {
    "office": -0.15,
    "commercial": 0.10,
    "residential": 0.05,
    "university": 0.0,
    "tourist": 0.25,
    "transport_hub": 0.05,
    "community": 0.05,
}


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type (1.0 when unknown)."""
    return LOCATION_FACTORS.get(normalize_key(business_circle_type), 1.0)


def category_diversity(categories: dict[str, float]) -> float:
    """Normalized Shannon entropy of the category composition, in [0, 1]."""
    positive = [float(v) for v in categories.values() if float(v) > 0]
    if len(positive) < 2:
        return 0.0
    total = sum(positive)
    shares = [v / total for v in positive]
    entropy = -sum(p * math.log(p) for p in shares)
    return entropy / math.log(len(shares))


def category_match_factor(categories: dict[str, float]) -> float:
    """Category match multiplier applied to in-store conversion (0.85 to 1.15)."""
    return 0.85 + 0.30 * category_diversity(categories)


def in_store_conversion_rate(project: Project) -> float:
    """Tier 2: in-store conversion rate after category match and influence factor."""
    rate = (
        project.conversion_rate
        * category_match_factor(project.categories)
        * project.category_influence_factor
    )
    return min(1.0, max(0.0, rate))


def order_conversion_rate(project: Project) -> float:
    """Tier 3: order conversion rate adjusted for the subsidy-driven price elasticity effect."""
    uplift = project.price_elasticity * project.subsidy_rate
    return min(1.0, BASE_ORDER_CONVERSION * (1.0 + uplift))


def subsidy_adjusted_price(project: Project) -> float:
    """Customer unit price after the platform subsidy."""
    return project.avg_item_price * (1.0 - project.subsidy_rate)


def build_history(base_level: float, business_circle_type: str) -> tuple[list[float], list[bool]]:
    """Simulate an 8-week daily order history with weekly and holiday patterns."""
    boost = WEEKEND_BOOST.get(normalize_key(business_circle_type), 0.0)
    pattern = [p * (1.0 + boost) if idx >= 5 else p for idx, p in enumerate(WEEK_PATTERN)]
    average_pattern = sum(pattern) / len(pattern)
    normalized = [p / average_pattern for p in pattern]

    history: list[float] = []
    holiday_flags: list[bool] = []
    for day in range(HISTORY_WEEKS * 7):
        is_holiday = (day % HOLIDAY_CYCLE_DAYS) in HOLIDAY_DAY_OFFSETS
        noise = 1.0 + 0.02 * math.sin(day * 1.7)
        multiplier = DEFAULT_HOLIDAY_MULTIPLIER if is_holiday else 1.0
        history.append(base_level * normalized[day % 7] * noise * multiplier)
        holiday_flags.append(is_holiday)
    return history, holiday_flags


def decompose_time_periods(base_level: float, business_circle_type: str) -> dict[str, Any]:
    """Derive weekday, weekend and holiday order curves with two-pass STL decomposition."""
    if base_level <= 0:
        return {
            "weekly_curve": [0.0] * 7,
            "period_daily_orders": {"weekday": 0.0, "weekend": 0.0, "holiday": 0.0},
            "average_daily_orders": 0.0,
            "holiday_multiplier": 1.0,
            "trend_level": 0.0,
            "seasonal_component": [0.0] * 7,
        }

    history, flags = build_history(base_level, business_circle_type)

    # First pass: estimate the weekly pattern and the holiday uplift.
    first = stl_decompose(history, period=7)
    level_first = mean(history)
    expected = [level_first + first["seasonal"][i % 7] for i in range(len(history))]
    holiday_idx = [i for i, flag in enumerate(flags) if flag]
    observed_holiday = mean(history[i] for i in holiday_idx)
    expected_holiday = mean(expected[i] for i in holiday_idx)
    holiday_ratio = observed_holiday / expected_holiday if expected_holiday > 0 else 1.0

    # Second pass: remove the holiday effect and decompose again.
    cleaned = [v / holiday_ratio if flag else v for v, flag in zip(history, flags)]
    second = stl_decompose(cleaned, period=7)
    level = mean(cleaned)
    weekly_curve = [max(0.0, level + s) for s in second["seasonal"]]
    weekday_avg = mean(weekly_curve[:5])
    weekend_avg = mean(weekly_curve[5:])
    holiday_avg = level * holiday_ratio
    average = (5 * weekday_avg + 2 * weekend_avg) / 7.0

    return {
        "weekly_curve": weekly_curve,
        "period_daily_orders": {
            "weekday": weekday_avg,
            "weekend": weekend_avg,
            "holiday": holiday_avg,
        },
        "average_daily_orders": average,
        "holiday_multiplier": holiday_ratio,
        "trend_level": level,
        "seasonal_component": second["seasonal"],
    }


def predict_daily_orders(project: Project) -> dict:
    """Forecast daily order volumes for a project.

    Returns:
        dict containing the conversion chain values, the subsidy-adjusted unit price,
        the base daily orders, the average daily orders, per-period daily orders
        (weekday / weekend / holiday) and the 7-day weekly curve.
    """
    location = location_factor(project.business_circle_type)
    exposure = project.daily_customers * location
    in_store = in_store_conversion_rate(project)
    order_conv = order_conversion_rate(project)
    base_daily_orders = exposure * in_store * order_conv

    curves = decompose_time_periods(base_daily_orders, project.business_circle_type)
    return {
        "daily_customers": project.daily_customers,
        "location_factor": location,
        "exposure": exposure,
        "category_diversity": category_diversity(project.categories),
        "category_match_factor": category_match_factor(project.categories),
        "category_influence_factor": project.category_influence_factor,
        "in_store_conversion": in_store,
        "order_conversion": order_conv,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "demand_uplift_from_subsidy": project.price_elasticity * project.subsidy_rate,
        "effective_unit_price": subsidy_adjusted_price(project),
        "base_daily_orders": base_daily_orders,
        "average_daily_orders": curves["average_daily_orders"],
        "period_daily_orders": curves["period_daily_orders"],
        "weekly_curve": curves["weekly_curve"],
        "holiday_multiplier": curves["holiday_multiplier"],
        "trend_level": curves["trend_level"],
        "seasonal_component": curves["seasonal_component"],
    }
