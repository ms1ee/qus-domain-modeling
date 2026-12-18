"""Order volume forecasting engine.

Conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity via platform subsidy and elasticity)
Fluctuation curves for weekday / weekend / holiday periods are produced with
an STL-style decomposition of a synthetic weekly history.
"""

from __future__ import annotations

import random
from typing import Any

from .seasonal import weekly_seasonal_indices

BASE_EXPOSURE_RATE = 0.50
MAX_EXPOSURE_RATE = 0.95
IN_STORE_BASE = 0.25
IN_STORE_SLOPE = 0.50
DEFAULT_CATEGORY_APPEAL = 0.70
MAX_SUBSIDY_RATE = 0.50

LOCATION_FACTORS: dict[str, float] = {
    "core": 1.20,
    "commercial": 1.15,
    "office": 1.10,
    "tourist": 1.05,
    "campus": 1.00,
    "school": 1.00,
    "community": 0.90,
    "residential": 0.90,
    "核心": 1.20,
    "商圈": 1.15,
    "写字楼": 1.10,
    "景区": 1.05,
    "高校": 1.00,
    "社区": 0.90,
}

CATEGORY_APPEAL: dict[str, float] = {
    "rice": 0.90,
    "meal": 0.90,
    "noodle": 0.85,
    "drink": 0.85,
    "beverage": 0.85,
    "snack": 0.80,
    "dessert": 0.80,
    "soup": 0.75,
    "salad": 0.70,
    "主食": 0.90,
    "饮品": 0.85,
    "小吃": 0.80,
    "甜品": 0.80,
    "汤": 0.75,
}

# Average day-of-week pattern for a restaurant, Monday first.
WEEKLY_PATTERN = (0.90, 0.92, 0.95, 1.00, 1.12, 1.30, 1.22)
HOLIDAY_UPLIFT = 1.35
HISTORY_WEEKS = 8
NOISE_SIGMA = 0.04
RANDOM_SEED = 20240101


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def get_location_factor(business_circle_type: str) -> float:
    """Location exposure multiplier derived from the business district type."""
    text = str(business_circle_type).lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword.lower() in text:
            return factor
    return 1.0


def get_category_appeal(category_name: str) -> float:
    """Appeal score (0-1) of a category, based on keyword matching."""
    text = str(category_name).lower()
    for keyword, appeal in CATEGORY_APPEAL.items():
        if keyword.lower() in text:
            return appeal
    return DEFAULT_CATEGORY_APPEAL


def calculate_exposure_rate(project: Any) -> float:
    """Share of potential customers exposed to the store (location based)."""
    factor = get_location_factor(project.business_circle_type)
    return _clamp(BASE_EXPOSURE_RATE * factor, 0.0, MAX_EXPOSURE_RATE)


def calculate_category_match(categories: dict[str, float]) -> float:
    """Proportion-weighted category appeal score (0-1)."""
    total = sum(max(float(v), 0.0) for v in categories.values())
    if total <= 0:
        return DEFAULT_CATEGORY_APPEAL
    weighted = sum(
        max(float(ratio), 0.0) * get_category_appeal(name)
        for name, ratio in categories.items()
    )
    return weighted / total


def calculate_in_store_conversion_rate(project: Any) -> float:
    """Share of exposed customers who enter the store, driven by category match."""
    score = calculate_category_match(project.categories)
    return _clamp(IN_STORE_BASE + IN_STORE_SLOPE * score, 0.0, 1.0)


def _effective_subsidy(project: Any) -> float:
    return _clamp(float(project.platform_subsidy_rate), 0.0, MAX_SUBSIDY_RATE)


def calculate_price_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Constant-elasticity demand multiplier for a price reduction caused by subsidy.

    A subsidy s lowers the price to P*(1-s); demand scales by (1-s)^(-e).
    """
    s = _clamp(float(subsidy_rate), 0.0, MAX_SUBSIDY_RATE)
    e = max(float(elasticity), 0.0)
    return (1.0 - s) ** (-e)


def calculate_customer_unit_price(project: Any) -> float:
    """Customer unit price after platform subsidy."""
    return float(project.avg_item_price) * (1.0 - _effective_subsidy(project))


def calculate_order_conversion_rate(project: Any) -> float:
    """Order conversion rate adjusted by price sensitivity."""
    multiplier = calculate_price_demand_multiplier(
        _effective_subsidy(project), project.price_elasticity_coefficient
    )
    return _clamp(float(project.conversion_rate) * multiplier, 0.0, 1.0)


def build_synthetic_history(
    base_orders: float, weeks: int = HISTORY_WEEKS, seed: int = RANDOM_SEED
) -> list[float]:
    """Generate a deterministic synthetic daily order history starting on Monday."""
    rng = random.Random(seed)
    history: list[float] = []
    for day in range(weeks * 7):
        noise = max(0.8, 1.0 + rng.gauss(0.0, NOISE_SIGMA))
        history.append(base_orders * WEEKLY_PATTERN[day % 7] * noise)
    return history


def build_fluctuation_curves(base_orders: float) -> list[dict[str, Any]]:
    """Build weekday, weekend and holiday order volume curves via STL decomposition."""
    if base_orders <= 0:
        return [
            {"period_type": "weekday", "seasonality_index": 0.0, "daily_order_volumes": [0.0] * 5},
            {"period_type": "weekend", "seasonality_index": 0.0, "daily_order_volumes": [0.0] * 2},
            {"period_type": "holiday", "seasonality_index": 0.0, "daily_order_volumes": [0.0] * 3},
        ]

    history = build_synthetic_history(base_orders)
    indices = weekly_seasonal_indices(history, period=7)  # Monday .. Sunday

    weekday_idx = indices[0:5]
    weekend_idx = indices[5:7]
    weekend_mean = sum(weekend_idx) / len(weekend_idx)
    holiday_idx = [
        weekend_idx[0] * HOLIDAY_UPLIFT,
        weekend_idx[1] * HOLIDAY_UPLIFT,
        weekend_mean * HOLIDAY_UPLIFT,
    ]

    return [
        {
            "period_type": "weekday",
            "seasonality_index": sum(weekday_idx) / len(weekday_idx),
            "daily_order_volumes": [round(base_orders * v, 2) for v in weekday_idx],
        },
        {
            "period_type": "weekend",
            "seasonality_index": weekend_mean,
            "daily_order_volumes": [round(base_orders * v, 2) for v in weekend_idx],
        },
        {
            "period_type": "holiday",
            "seasonality_index": sum(holiday_idx) / len(holiday_idx),
            "daily_order_volumes": [round(base_orders * v, 2) for v in holiday_idx],
        },
    ]


def predict_daily_orders(project: Any) -> dict:
    """Predict average daily orders and related forecast details for a project."""
    location_factor = get_location_factor(project.business_circle_type)
    exposure_rate = calculate_exposure_rate(project)
    exposed_customers = float(project.daily_customers) * exposure_rate

    category_match = calculate_category_match(project.categories)
    in_store_rate = calculate_in_store_conversion_rate(project)
    in_store_visitors = exposed_customers * in_store_rate

    subsidy = _effective_subsidy(project)
    demand_multiplier = calculate_price_demand_multiplier(
        subsidy, project.price_elasticity_coefficient
    )
    order_rate = calculate_order_conversion_rate(project)
    category_factor = float(project.category_influence_factor)

    base_orders = in_store_visitors * order_rate
    predicted = base_orders * category_factor

    history = build_synthetic_history(predicted)
    weekly_indices = weekly_seasonal_indices(history, period=7) if predicted > 0 else [1.0] * 7

    return {
        "location_factor": location_factor,
        "exposure_rate": exposure_rate,
        "exposed_customers": exposed_customers,
        "category_match_score": category_match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": float(project.price_elasticity_coefficient),
        "price_demand_multiplier": demand_multiplier,
        "order_conversion_rate": order_rate,
        "category_influence_factor": category_factor,
        "customer_unit_price": calculate_customer_unit_price(project),
        "predicted_daily_orders": float(predicted),
        "average_daily_orders": float(predicted),
        "weekly_seasonal_indices": [float(v) for v in weekly_indices],
        "fluctuation_curves": build_fluctuation_curves(predicted),
    }
