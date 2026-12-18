"""Three-tier order volume forecasting engine with STL-based fluctuation curves.

Forecast chain:
    exposure (daily customers x location factor)
      -> in-store conversion (conversion rate x category match)
      -> order conversion (price sensitivity)
      -> platform subsidy uplift (price elasticity model)
      -> category influence factor
"""

from __future__ import annotations

import random
from typing import Any, Dict, List, Tuple

import pandas as pd

from ..core.project_models import Project
from .stl_decomposition import stl_decompose

REFERENCE_PRICE = 30.0
BASE_ORDER_CONVERSION = 0.80
PRICE_SENSITIVITY = 0.35
MIN_ORDER_CONVERSION = 0.20
CATEGORY_MATCH_BOUNDS = (0.70, 1.30)

HISTORY_YEAR = 2024
HISTORY_SEED = 20240
DAY_OF_WEEK_PATTERN: Tuple[float, ...] = (0.92, 0.94, 0.96, 1.00, 1.08, 1.20, 1.12)
HOLIDAY_MULTIPLIER = 1.35
HOLIDAY_DATES = frozenset({(1, 1), (5, 1), (5, 2), (5, 3), (10, 1), (10, 2), (10, 3), (12, 25)})

# Keyword -> exposure factor, matched against the business circle type text.
LOCATION_EXPOSURE_FACTORS: Tuple[Tuple[str, float], ...] = (
    ("transport", 1.20),
    ("station", 1.20),
    ("tourist", 1.15),
    ("mall", 1.15),
    ("shopping", 1.15),
    ("commercial", 1.10),
    ("scenic", 1.10),
    ("business", 1.05),
    ("office", 1.05),
    ("university", 1.00),
    ("school", 1.00),
    ("street", 1.00),
    ("residential", 0.95),
    ("community", 0.95),
    ("industrial", 0.85),
)

# Keyword -> appeal factor, matched against category names.
CATEGORY_APPEAL_FACTORS: Tuple[Tuple[str, float], ...] = (
    ("drink", 1.10),
    ("beverage", 1.10),
    ("coffee", 1.10),
    ("tea", 1.08),
    ("dessert", 1.08),
    ("combo", 1.06),
    ("snack", 1.05),
    ("set", 1.04),
    ("salad", 0.97),
    ("rice", 1.00),
    ("noodle", 1.00),
    ("staple", 1.00),
    ("breakfast", 1.00),
)


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _location_factor(business_circle_type: str) -> float:
    text = business_circle_type.lower()
    for keyword, factor in LOCATION_EXPOSURE_FACTORS:
        if keyword in text:
            return factor
    return 1.0


def _category_appeal(category_name: str) -> float:
    text = category_name.lower()
    for keyword, factor in CATEGORY_APPEAL_FACTORS:
        if keyword in text:
            return factor
    return 1.0


def _category_match(categories: Dict[str, float]) -> float:
    """Proportion-weighted appeal of the category mix, bounded around 1.0."""
    positive = {name: ratio for name, ratio in categories.items() if ratio > 0}
    total = sum(positive.values())
    if total <= 0:
        return 1.0
    score = sum(ratio * _category_appeal(name) for name, ratio in positive.items()) / total
    return _clamp(score, *CATEGORY_MATCH_BOUNDS)


def _order_conversion_rate(customer_price: float) -> float:
    """Order conversion decreases as the customer price rises above the reference price."""
    if customer_price <= 0:
        return BASE_ORDER_CONVERSION
    relative_price = customer_price / REFERENCE_PRICE
    penalty = PRICE_SENSITIVITY * max(0.0, relative_price - 1.0)
    return _clamp(BASE_ORDER_CONVERSION * (1.0 - penalty), MIN_ORDER_CONVERSION, BASE_ORDER_CONVERSION)


def build_fluctuation_curves(base_orders: float, seed: int = HISTORY_SEED) -> Dict[str, float]:
    """Generate average daily order volumes for weekday, weekend and holiday periods.

    A synthetic daily order history for one year is generated from the base
    forecast, weekday/weekend patterns, holiday multipliers and random noise.
    STL decomposition is then applied and the fitted (trend + seasonal) values
    are averaged per period type.
    """
    if base_orders <= 0:
        return {"weekday": 0.0, "weekend": 0.0, "holiday": 0.0}

    dates = pd.date_range(start=f"{HISTORY_YEAR}-01-01", end=f"{HISTORY_YEAR}-12-31", freq="D")
    holiday_mask = pd.Series([(day.month, day.day) in HOLIDAY_DATES for day in dates], index=dates)
    weekend_mask = pd.Series(dates.dayofweek >= 5, index=dates)

    rng = random.Random(seed)
    values: List[float] = []
    for day, is_holiday in zip(dates, holiday_mask.tolist()):
        factor = DAY_OF_WEEK_PATTERN[day.dayofweek]
        if is_holiday:
            factor *= HOLIDAY_MULTIPLIER
        values.append(base_orders * factor * (1.0 + rng.gauss(0.0, 0.03)))
    series = pd.Series(values, index=dates, dtype=float)

    decomposition = stl_decompose(series, period=7)
    fitted = decomposition["trend"] + decomposition["seasonal"]
    overall = float(series.mean())

    weekday_mask = (~weekend_mask) & (~holiday_mask)
    weekend_only = weekend_mask & (~holiday_mask)

    def scaled(component: pd.Series) -> float:
        if component.empty or overall <= 0:
            return 0.0
        return float(component.mean()) / overall * base_orders

    return {
        "weekday": scaled(fitted[weekday_mask]),
        "weekend": scaled(fitted[weekend_only]),
        "holiday": scaled(series[holiday_mask]),
    }


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and related conversion-chain intermediates."""
    location_factor = _location_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    category_match = _category_match(project.categories)
    in_store_conversion = _clamp(project.conversion_rate * category_match, 0.0, 1.0)

    subsidy_rate = float(project.platform_subsidy_rate)
    elasticity = float(project.price_elasticity_coefficient)
    subsidy_uplift = 1.0 + elasticity * subsidy_rate
    customer_unit_price = project.avg_item_price * (1.0 - subsidy_rate)
    order_conversion = _order_conversion_rate(customer_unit_price)

    influence = float(project.category_influence_factor)
    predicted_orders = exposure * in_store_conversion * order_conversion * subsidy_uplift * influence

    fluctuation = build_fluctuation_curves(predicted_orders)
    curves = [
        {"periodType": "weekday", "averageDailyOrders": fluctuation["weekday"]},
        {"periodType": "weekend", "averageDailyOrders": fluctuation["weekend"]},
        {"periodType": "holiday", "averageDailyOrders": fluctuation["holiday"]},
    ]

    return {
        "predicted_daily_orders": float(predicted_orders),
        "exposure": float(exposure),
        "location_factor": float(location_factor),
        "category_match_score": float(category_match),
        "in_store_conversion_rate": float(in_store_conversion),
        "order_conversion_rate": float(order_conversion),
        "platform_subsidy_rate": subsidy_rate,
        "price_elasticity_coefficient": elasticity,
        "subsidy_demand_uplift": float(subsidy_uplift),
        "category_influence_factor": influence,
        "customer_unit_price": float(customer_unit_price),
        "fluctuation_curves": fluctuation,
        "volume_fluctuation_curves": curves,
    }
