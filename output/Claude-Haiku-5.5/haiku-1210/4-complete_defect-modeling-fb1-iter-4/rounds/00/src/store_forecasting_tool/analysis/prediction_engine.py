"""Three-tier order volume forecasting engine.

Chain: exposure prediction (location factors) -> in-store conversion (category
match) -> order conversion (platform subsidy and price elasticity), multiplied by
the category influence factor. Volume fluctuation curves for weekdays, weekends
and holidays are derived with an STL-style decomposition of a synthetic daily
history built from the weekly demand pattern.
"""

from __future__ import annotations

import random
from typing import Any, Dict, List

from ..config import (
    BASE_ORDER_CONVERSION,
    CATEGORY_APPEAL,
    DEFAULT_CATEGORY_APPEAL,
    DEFAULT_LOCATION_FACTOR,
    HISTORY_DAYS,
    HISTORY_NOISE,
    HISTORY_SEED,
    HOLIDAY_BOOST,
    HOLIDAY_DAYS,
    LOCATION_FACTORS,
    WEEKLY_PATTERN,
)
from ..core.project_models import Project
from .stl import stl_decompose

DECOMPOSITION_METHOD = "STL-style decomposition (period=7, trend+seasonal+residual)"


def _norm(text: str) -> str:
    return str(text).strip().lower()


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier for the business district type (keyword match)."""
    text = _norm(business_circle_type)
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match(categories: Dict[str, float]) -> float:
    """Proportion-weighted category appeal used for in-store conversion."""
    total = sum(max(v, 0.0) for v in categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(
        max(v, 0.0) * CATEGORY_APPEAL.get(_norm(k), DEFAULT_CATEGORY_APPEAL)
        for k, v in categories.items()
    )
    return weighted / total


def order_conversion_rate(subsidy_rate: float, price_elasticity: float) -> float:
    """Order conversion boosted by the demand uplift of a platform subsidy.

    Price change = -subsidy_rate, demand change = elasticity * price change.
    """
    uplift = 1.0 + price_elasticity * max(subsidy_rate, 0.0)
    return min(BASE_ORDER_CONVERSION * uplift, 1.0)


def customer_unit_price(avg_item_price: float, subsidy_rate: float) -> float:
    """Customer-facing unit price after the platform subsidy."""
    return avg_item_price * (1.0 - subsidy_rate)


def _synthetic_history(base_orders: float) -> List[float]:
    rng = random.Random(HISTORY_SEED)
    holidays = set(HOLIDAY_DAYS)
    values: List[float] = []
    for day in range(HISTORY_DAYS):
        multiplier = WEEKLY_PATTERN[day % 7]
        if day in holidays:
            multiplier *= HOLIDAY_BOOST
        noise = 1.0 + rng.uniform(-HISTORY_NOISE, HISTORY_NOISE)
        values.append(base_orders * multiplier * noise)
    return values


def build_volume_fluctuation(base_orders: float) -> Dict[str, Any]:
    """Order volume fluctuation curves for weekdays, weekends and holidays."""
    if base_orders <= 0:
        return {
            "weekday": [0.0] * 5,
            "weekend": [0.0] * 2,
            "holiday": [0.0],
            "weekly_seasonal": [0.0] * 7,
            "holiday_uplift": 0.0,
            "decomposition_method": DECOMPOSITION_METHOD,
        }
    history = _synthetic_history(base_orders)
    decomposition = stl_decompose(history, period=7)
    pattern = decomposition["seasonal_pattern"]
    level = sum(history) / len(history)
    weekly = [round(level + pattern[i], 2) for i in range(7)]

    holiday_values = [history[d] for d in HOLIDAY_DAYS if d < len(history)]
    if holiday_values:
        holiday_orders = round(sum(holiday_values) / len(holiday_values), 2)
    else:
        holiday_orders = round(level * HOLIDAY_BOOST, 2)
    holiday_uplift = round(holiday_orders / level, 4) if level > 0 else 0.0

    return {
        "weekday": weekly[:5],
        "weekend": weekly[5:],
        "holiday": [holiday_orders],
        "weekly_seasonal": weekly,
        "holiday_uplift": holiday_uplift,
        "decomposition_method": DECOMPOSITION_METHOD,
    }


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and related demand indicators for a project."""
    subsidy_rate = float(project.platform_subsidy_rate)
    elasticity = float(project.price_elasticity)
    influence = float(project.category_influence_factor)

    location = location_factor(project.business_circle_type)
    exposure = max(project.daily_customers, 0.0) * location

    cat_match = category_match(project.categories)
    in_store_rate = min(max(project.conversion_rate, 0.0) * cat_match, 1.0)
    in_store_customers = exposure * in_store_rate

    order_rate = order_conversion_rate(subsidy_rate, elasticity)
    daily_orders = in_store_customers * order_rate * influence

    unit_price = customer_unit_price(project.avg_item_price, subsidy_rate)
    curves = build_volume_fluctuation(daily_orders)

    return {
        "exposure": exposure,
        "location_factor": location,
        "category_match": cat_match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_customers": in_store_customers,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": elasticity,
        "demand_uplift_from_subsidy": elasticity * subsidy_rate,
        "category_influence_factor": influence,
        "original_unit_price": project.avg_item_price,
        "customer_unit_price": unit_price,
        "daily_orders": daily_orders,
        "predicted_daily_orders": daily_orders,
        "volume_fluctuation": curves,
    }
