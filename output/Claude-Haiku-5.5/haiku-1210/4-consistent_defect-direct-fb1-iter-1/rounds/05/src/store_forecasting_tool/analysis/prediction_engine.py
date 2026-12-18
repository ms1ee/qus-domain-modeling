"""Order volume forecasting engine.

Conversion chain:
    exposure (location factor x passing customers)
      -> in-store conversion (conversion rate x category match x category influence)
      -> order conversion (price elasticity model driven by platform subsidy)

Day-type fluctuation (weekday / weekend / holiday) is obtained by decomposing a
synthetic multi-week order history with a simplified STL algorithm.
"""

from __future__ import annotations

import math
from typing import Dict, List

import pandas as pd

LOCATION_FACTORS: Dict[str, float] = {
    "cbd": 1.20,
    "transport hub": 1.25,
    "office": 1.15,
    "tourist": 1.15,
    "campus": 1.10,
    "mixed": 1.05,
    "residential": 1.00,
}
DEFAULT_LOCATION_FACTOR = 0.90

CATEGORY_MATCH_WEIGHTS: Dict[str, float] = {
    "staple": 1.00,
    "main": 1.00,
    "snack": 1.10,
    "side": 1.05,
    "dessert": 1.10,
    "beverage": 0.90,
    "drink": 0.90,
}

BASE_ORDER_CONVERSION = 0.80
MAX_ORDER_CONVERSION = 0.95

# Assumed day-of-week pattern (Monday first) used to synthesise the history.
WEEKDAY_PATTERN = (0.92, 0.94, 0.96, 1.00, 1.12, 1.22, 1.10)
SYNTHETIC_HOLIDAY_UPLIFT = 1.35
SYNTHETIC_WEEKS = 8
HOLIDAY_INDEXES = (6, 7, 20, 21, 34, 35)

# Share of daily orders by hour (0-23) for each day type.
WEEKDAY_PROFILE: Dict[int, float] = {
    7: 0.02, 8: 0.04, 9: 0.03, 10: 0.04, 11: 0.10, 12: 0.16, 13: 0.10, 14: 0.04,
    15: 0.03, 16: 0.04, 17: 0.07, 18: 0.12, 19: 0.12, 20: 0.07, 21: 0.03, 22: 0.01,
}
WEEKEND_PROFILE: Dict[int, float] = {
    8: 0.02, 9: 0.03, 10: 0.05, 11: 0.09, 12: 0.14, 13: 0.12, 14: 0.07, 15: 0.05,
    16: 0.05, 17: 0.06, 18: 0.08, 19: 0.12, 20: 0.10, 21: 0.05, 22: 0.02,
}


def get_location_factor(business_circle_type: str) -> float:
    """Location exposure factor based on the business district type."""
    return LOCATION_FACTORS.get(str(business_circle_type).strip().lower(), DEFAULT_LOCATION_FACTOR)


def get_category_match(categories: Dict[str, float]) -> float:
    """Weighted category match score (around 1.0 for a balanced menu)."""
    total = sum(max(0.0, float(r)) for r in categories.values())
    if total <= 0:
        return 1.0
    score = sum(
        max(0.0, float(ratio)) * CATEGORY_MATCH_WEIGHTS.get(str(name).strip().lower(), 1.0)
        for name, ratio in categories.items()
    )
    return score / total


def get_order_conversion(avg_item_price: float, subsidy_rate: float, elasticity: float) -> Dict[str, float]:
    """Order conversion under a platform subsidy.

    The subsidy lowers the customer unit price to ``price * (1 - subsidy)``.
    Under a constant elasticity model demand scales with ``(P0 / P1) ** elasticity``.
    """
    subsidy = min(max(float(subsidy_rate), 0.0), 0.9)
    effective_price = float(avg_item_price) * (1.0 - subsidy)
    if effective_price > 0 and avg_item_price > 0:
        demand_multiplier = (float(avg_item_price) / effective_price) ** float(elasticity)
    else:
        demand_multiplier = 1.0
    order_conversion = min(MAX_ORDER_CONVERSION, BASE_ORDER_CONVERSION * demand_multiplier)
    return {
        "effective_unit_price": effective_price,
        "demand_multiplier": demand_multiplier,
        "order_conversion": order_conversion,
    }


def stl_decompose(series, period: int = 7, iterations: int = 2) -> Dict[str, pd.Series]:
    """Simplified multiplicative STL decomposition with robust iterations.

    Returns a dict with ``trend``, ``seasonal``, ``remainder`` (all pd.Series)
    and ``pattern`` (mean-one seasonal factor per position in the cycle).
    """
    values = pd.Series(series, dtype=float).reset_index(drop=True).clip(lower=1e-9)
    cycle = pd.Series([i % period for i in range(len(values))], index=values.index)
    seasonal = pd.Series(1.0, index=values.index)
    weights = pd.Series(1.0, index=values.index)
    trend = values.copy()
    remainder = pd.Series(1.0, index=values.index)
    pattern = pd.Series(1.0, index=range(period))

    for _ in range(iterations):
        deseasonalised = values / seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        ratio = values / trend
        weighted_sum = (ratio * weights).groupby(cycle).sum()
        weight_total = weights.groupby(cycle).sum()
        pattern = weighted_sum / weight_total
        pattern = pattern / pattern.mean()
        seasonal = cycle.map(pattern).astype(float)
        remainder = values / (trend * seasonal)
        abs_residual = (remainder - 1.0).abs()
        scale = 6.0 * abs_residual.median()
        if scale > 0:
            u = abs_residual / scale
            weights = ((1.0 - u ** 2) ** 2).where(u < 1.0, 0.0)
        else:
            weights = pd.Series(1.0, index=values.index)

    return {"trend": trend, "seasonal": seasonal, "remainder": remainder, "pattern": pattern}


def _mean(values) -> float:
    cleaned = [float(v) for v in values if math.isfinite(float(v))]
    return sum(cleaned) / len(cleaned) if cleaned else 1.0


def _estimate_day_factors(base: float) -> Dict[str, object]:
    """Build a synthetic history around ``base`` and decompose it into day-type factors."""
    if base <= 0:
        return {"weekday": 1.0, "weekend": 1.0, "holiday": 1.0, "daily_pattern": [1.0] * 7}

    total_days = SYNTHETIC_WEEKS * 7
    holiday_flags = [i in HOLIDAY_INDEXES for i in range(total_days)]
    history: List[float] = []
    for i in range(total_days):
        noise = 1.0 + 0.02 * math.sin(2 * math.pi * i / 11.0)
        uplift = SYNTHETIC_HOLIDAY_UPLIFT if holiday_flags[i] else 1.0
        history.append(base * WEEKDAY_PATTERN[i % 7] * uplift * noise)

    decomposition = stl_decompose(history, period=7)
    pattern = [float(decomposition["pattern"].loc[d]) for d in range(7)]
    weekday = _mean(pattern[:5])
    weekend = _mean(pattern[5:])

    remainder = decomposition["remainder"]
    holiday_values = [float(remainder.iloc[i]) for i in range(total_days) if holiday_flags[i]]
    normal_values = [float(remainder.iloc[i]) for i in range(total_days) if not holiday_flags[i]]
    holiday_ratio = _mean(holiday_values) / _mean(normal_values) if _mean(normal_values) > 0 else 1.0
    holiday = min(2.0, max(1.0, holiday_ratio))

    return {
        "weekday": round(weekday, 4),
        "weekend": round(weekend, 4),
        "holiday": round(holiday, 4),
        "daily_pattern": [round(p, 4) for p in pattern],
    }


def _hourly_curve(total: float, profile: Dict[int, float]) -> List[float]:
    weights = [profile.get(hour, 0.0) for hour in range(24)]
    weight_sum = sum(weights)
    if weight_sum <= 0:
        return [0.0] * 24
    return [round(total * w / weight_sum, 2) for w in weights]


def predict_daily_orders(project) -> dict:
    """Predict average daily orders and day-type fluctuation curves for a project."""
    location_factor = get_location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * location_factor

    category_match = get_category_match(project.categories)
    in_store_rate = min(
        1.0,
        float(project.conversion_rate) * category_match * float(project.category_influence),
    )

    order_info = get_order_conversion(
        float(project.avg_item_price), float(project.subsidy_rate), float(project.price_elasticity)
    )
    order_conversion = order_info["order_conversion"]

    daily_orders = exposure * in_store_rate * order_conversion
    factors = _estimate_day_factors(daily_orders)

    weekday_orders = daily_orders * factors["weekday"]
    weekend_orders = daily_orders * factors["weekend"]
    holiday_orders = daily_orders * factors["holiday"]

    weekday_curve = _hourly_curve(weekday_orders, WEEKDAY_PROFILE)
    weekend_curve = _hourly_curve(weekend_orders, WEEKEND_PROFILE)
    holiday_curve = _hourly_curve(holiday_orders, WEEKEND_PROFILE)
    curves = {
        "weekday": weekday_curve,
        "weekend": weekend_curve,
        "holiday": holiday_curve,
    }

    return {
        "exposure": round(exposure, 2),
        "location_factor": round(location_factor, 4),
        "category_match": round(category_match, 4),
        "category_influence": float(project.category_influence),
        "in_store_conversion": round(in_store_rate, 4),
        "order_conversion": round(order_conversion, 4),
        "demand_multiplier": round(order_info["demand_multiplier"], 4),
        "subsidy_rate": float(project.subsidy_rate),
        "price_elasticity": float(project.price_elasticity),
        "effective_unit_price": round(order_info["effective_unit_price"], 2),
        "predicted_daily_orders": round(daily_orders, 2),
        "weekday_factor": factors["weekday"],
        "weekend_factor": factors["weekend"],
        "holiday_factor": factors["holiday"],
        "daily_pattern": factors["daily_pattern"],
        "weekday_orders": round(weekday_orders, 2),
        "weekend_orders": round(weekend_orders, 2),
        "holiday_orders": round(holiday_orders, 2),
        "fluctuation_curves": curves,
        "weekday": weekday_curve,
        "weekend": weekend_curve,
        "holiday": holiday_curve,
    }
