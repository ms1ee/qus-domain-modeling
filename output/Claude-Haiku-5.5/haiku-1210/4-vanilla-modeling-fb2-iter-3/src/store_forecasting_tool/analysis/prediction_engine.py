"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factors) -> in-store conversion (category match)
    -> order conversion (price sensitivity with platform subsidy).
Demand fluctuation curves for weekday / weekend / holiday are derived with an
STL-style decomposition of a simulated weekly order history.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
)
from .time_series import stl_decompose

EXPOSURE_BASE_RATE = 0.85
BASE_ORDER_CONVERSION = 0.35
HOLIDAY_UPLIFT = 1.25
WEEKS_OF_HISTORY = 8
OPERATING_HOURS: List[int] = list(range(10, 22))
_RAW_HOURLY_WEIGHTS = [0.5, 1.5, 2.5, 1.2, 0.6, 0.7, 1.0, 1.8, 2.2, 1.4, 0.8, 0.4]
HOURLY_SHARE: List[float] = [w / sum(_RAW_HOURLY_WEIGHTS) for w in _RAW_HOURLY_WEIGHTS]

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "commercial": 1.15,
    "office": 1.05,
    "residential": 0.95,
    "campus": 1.00,
    "tourist": 1.10,
    "transit": 1.20,
    "mixed": 1.00,
}

WEEKEND_UPLIFT: Dict[str, float] = {
    "commercial": 1.15,
    "office": 0.75,
    "residential": 1.20,
    "campus": 0.90,
    "tourist": 1.25,
    "transit": 0.95,
    "mixed": 1.05,
}

# Category appeal multipliers matched by keyword in the category name.
CATEGORY_APPEAL: Dict[str, float] = {
    "beverage": 1.10,
    "drink": 1.10,
    "dessert": 1.08,
    "snack": 1.05,
    "set meal": 1.03,
    "staple": 1.00,
    "main": 1.00,
}


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _circle_key(project: Any) -> str:
    return str(getattr(project, "business_circle_type", "")).strip().lower()


def location_exposure_rate(project: Any) -> float:
    """Stage 1: exposure rate driven by the location (business district) type."""
    factor = LOCATION_EXPOSURE_FACTORS.get(_circle_key(project), 1.0)
    return _clamp(EXPOSURE_BASE_RATE * factor)


def category_match_score(categories: Dict[str, float]) -> float:
    """Stage 2 helper: proportion-weighted category appeal, centred on 1.0."""
    positive = {k: float(v) for k, v in categories.items() if float(v) > 0}
    total = sum(positive.values())
    if total <= 0:
        return 1.0
    score = 0.0
    for name, ratio in positive.items():
        lowered = name.lower()
        appeal = 1.0
        for keyword, value in CATEGORY_APPEAL.items():
            if keyword in lowered:
                appeal = value
                break
        score += ratio * appeal
    return score / total


def price_uplift(avg_price: float, subsidy_rate: float, elasticity: float) -> Tuple[float, float]:
    """Stage 3 helper: returns ``(demand_uplift, customer_unit_price)``.

    The platform subsidy lowers the customer unit price; demand responds by the
    constant-elasticity model ``uplift = (P1 / P0) ** (-elasticity)``.
    """
    subsidy = _clamp(subsidy_rate, 0.0, 0.95)
    customer_price = avg_price * (1.0 - subsidy)
    if avg_price <= 0:
        return 1.0, customer_price
    ratio = customer_price / avg_price
    if ratio <= 0:
        return 1.0, customer_price
    return ratio ** (-float(elasticity)), customer_price


def simulate_weekly_history(base_orders: float, weekend_uplift: float, weeks: int = WEEKS_OF_HISTORY) -> List[float]:
    """Deterministic synthetic daily order history (Monday-first) for decomposition."""
    pattern = [1.0] * 5 + [weekend_uplift] * 2
    history: List[float] = []
    for day in range(weeks * 7):
        wobble = 1.0 + 0.03 * math.sin(day * 0.9) + 0.02 * math.cos(day * 0.37)
        history.append(base_orders * pattern[day % 7] * wobble)
    return history


def weekly_seasonal_factors(base_orders: float, weekend_uplift: float) -> List[float]:
    """Day-of-week seasonal factors (Mon..Sun, mean 1) from STL-style decomposition."""
    if base_orders <= 0:
        return [1.0] * 7
    history = simulate_weekly_history(base_orders, weekend_uplift)
    return stl_decompose(history, period=7)["seasonal"]


def predict_daily_orders(project: Any) -> Dict[str, Any]:
    """Forecast average daily orders and demand curves for a project.

    Returns a dict with keys including ``predicted_daily_orders``,
    ``customer_unit_price``, ``avg_item_price``, ``conversion_stages`` (list of
    dicts with ``stage_name``, ``conversion_rate``, ``volume``), ``demand_curves``
    (list of dicts with ``period_type``, ``daily_total``, ``volume_values``) and
    ``hours``.
    """
    subsidy = float(getattr(project, "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE))
    elasticity = float(getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY))
    category_factor = float(getattr(project, "category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR))

    avg_price = float(project.avg_item_price)
    daily_customers = float(project.daily_customers)
    conversion_rate = float(project.conversion_rate)

    # Stage 1: exposure
    exposure_rate = location_exposure_rate(project)
    exposure_count = daily_customers * exposure_rate

    # Stage 2: in-store conversion (category match and category influence)
    category_score = category_match_score(dict(project.categories))
    in_store_rate = _clamp(conversion_rate * category_score * category_factor)
    in_store_count = exposure_count * in_store_rate

    # Stage 3: order conversion (price sensitivity under platform subsidy)
    uplift, customer_price = price_uplift(avg_price, subsidy, elasticity)
    order_rate = _clamp(BASE_ORDER_CONVERSION * uplift)
    predicted_orders = in_store_count * order_rate

    # Time-series fluctuation curves via STL-style decomposition
    weekend_uplift = WEEKEND_UPLIFT.get(_circle_key(project), 1.0)
    seasonal = weekly_seasonal_factors(predicted_orders, weekend_uplift)
    weekday_factor = sum(seasonal[:5]) / 5.0
    weekend_factor = sum(seasonal[5:]) / 2.0
    holiday_factor = weekend_factor * HOLIDAY_UPLIFT

    demand_curves: List[Dict[str, Any]] = []
    for period_type, factor in (
        ("weekday", weekday_factor),
        ("weekend", weekend_factor),
        ("holiday", holiday_factor),
    ):
        daily_total = predicted_orders * factor
        demand_curves.append(
            {
                "period_type": period_type,
                "daily_total": daily_total,
                "volume_values": [daily_total * share for share in HOURLY_SHARE],
            }
        )

    conversion_stages = [
        {"stage_name": "exposure", "conversion_rate": exposure_rate, "volume": exposure_count},
        {"stage_name": "in_store", "conversion_rate": in_store_rate, "volume": in_store_count},
        {"stage_name": "order", "conversion_rate": order_rate, "volume": predicted_orders},
    ]

    return {
        "predicted_daily_orders": float(predicted_orders),
        "customer_unit_price": float(customer_price),
        "avg_item_price": avg_price,
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "price_uplift": float(uplift),
        "category_influence_factor": category_factor,
        "category_match_score": float(category_score),
        "exposure_rate": float(exposure_rate),
        "exposure_count": float(exposure_count),
        "in_store_rate": float(in_store_rate),
        "in_store_count": float(in_store_count),
        "order_conversion_rate": float(order_rate),
        "conversion_stages": conversion_stages,
        "weekly_seasonal_factors": seasonal,
        "demand_curves": demand_curves,
        "hours": list(OPERATING_HOURS),
    }
