"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).
Weekday / weekend / holiday fluctuation is obtained by STL decomposition of a
synthetic eight-week demand history.
"""

from __future__ import annotations

import random
from typing import Dict, List, Sequence, Tuple

from ..core.project_models import Project
from .stl import stl_decompose

BASE_IN_STORE_CONVERSION = 0.5
DEFAULT_CATEGORY_WEIGHT = 0.9
DEFAULT_LOCATION_FACTOR = 1.0
DEFAULT_WEEKEND_LIFT = 1.0
DEFAULT_HOLIDAY_LIFT = 1.2
SIMULATION_SEED = 20240101
SIMULATION_WEEKS = 8
DAY_NOISE_SD = 0.03

WEEKDAY_NAMES: Tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_SHAPE: Tuple[float, ...] = (0.95, 0.95, 0.97, 1.00, 1.08, 1.00, 0.90)

LOCATION_EXPOSURE_FACTORS: Tuple[Tuple[str, float], ...] = (
    ("transport", 1.25),
    ("commercial", 1.20),
    ("tourist", 1.15),
    ("office", 1.10),
    ("university", 1.05),
    ("campus", 1.05),
    ("mixed", 1.00),
    ("residential", 0.90),
    ("community", 0.90),
)

WEEKEND_LIFT: Tuple[Tuple[str, float], ...] = (
    ("tourist", 1.25),
    ("residential", 1.15),
    ("commercial", 1.10),
    ("transport", 1.00),
    ("university", 0.95),
    ("office", 0.80),
)

HOLIDAY_LIFT: Tuple[Tuple[str, float], ...] = (
    ("tourist", 1.40),
    ("commercial", 1.30),
    ("residential", 1.20),
    ("transport", 1.10),
    ("university", 0.90),
    ("office", 0.80),
)

CATEGORY_CONVERSION_WEIGHTS: Tuple[Tuple[str, float], ...] = (
    ("set", 1.05),
    ("combo", 1.05),
    ("meal", 1.00),
    ("staple", 1.00),
    ("rice", 1.00),
    ("noodle", 1.00),
    ("main", 1.00),
    ("dessert", 0.90),
    ("snack", 0.90),
    ("side", 0.90),
    ("beverage", 0.85),
    ("drink", 0.85),
)


def _keyword_value(text: str, table: Sequence[Tuple[str, float]], default: float) -> float:
    for keyword, value in table:
        if keyword in text:
            return value
    return default


def _location_factor(business_circle_type: str) -> float:
    return _keyword_value(business_circle_type.lower(), LOCATION_EXPOSURE_FACTORS, DEFAULT_LOCATION_FACTOR)


def _category_match_score(categories: Dict[str, float]) -> float:
    """Ratio-weighted average of category conversion weights (about 1.0 when neutral)."""
    positive = {name: value for name, value in categories.items() if value > 0}
    total = sum(positive.values())
    if total <= 0:
        return 1.0
    score = 0.0
    for name, value in positive.items():
        weight = _keyword_value(name.lower(), CATEGORY_CONVERSION_WEIGHTS, DEFAULT_CATEGORY_WEIGHT)
        score += value * weight
    return score / total


def _weekly_profile(project: Project) -> Tuple[List[float], float, float, float]:
    """Return (7-day index normalised to mean 1, weekday index, weekend index, holiday lift).

    The index is estimated from a synthetic demand history whose shape depends on
    the business district type, decomposed with STL.
    """
    circle = project.business_circle_type.lower()
    weekend_lift = _keyword_value(circle, WEEKEND_LIFT, DEFAULT_WEEKEND_LIFT)
    holiday_lift = _keyword_value(circle, HOLIDAY_LIFT, DEFAULT_HOLIDAY_LIFT)

    pattern = [
        WEEKDAY_SHAPE[day] * (weekend_lift if day >= 5 else 1.0) for day in range(7)
    ]

    rng = random.Random(SIMULATION_SEED)
    series = [
        100.0 * pattern[day % 7] * (1.0 + rng.gauss(0.0, DAY_NOISE_SD))
        for day in range(7 * SIMULATION_WEEKS)
    ]

    decomposition = stl_decompose(series, period=7)
    trend = decomposition["trend"]
    level = sum(trend) / len(trend)
    if level <= 0:
        level = 1.0

    raw = [(level + decomposition["seasonal"][phase]) / level for phase in range(7)]
    mean_raw = sum(raw) / 7.0
    index = [value / mean_raw for value in raw]

    weekday_index = sum(index[:5]) / 5.0
    weekend_index = sum(index[5:]) / 2.0
    return index, weekday_index, weekend_index, holiday_lift


def predict_daily_orders(project: Project) -> dict:
    """Forecast the average daily orders and the fluctuation curve for a project."""
    subsidy = min(max(project.subsidy_rate, 0.0), 0.99)
    elasticity = max(project.price_elasticity, 0.0)

    location_factor = _location_factor(project.business_circle_type)
    exposure = max(project.daily_customers, 0.0) * location_factor

    category_match = _category_match_score(project.categories)
    in_store_conversion = min(1.0, BASE_IN_STORE_CONVERSION * category_match)

    price_multiplier = (1.0 - subsidy) ** (-elasticity)
    effective_unit_price = project.avg_item_price * (1.0 - subsidy)
    order_conversion = min(1.0, max(project.conversion_rate, 0.0) * price_multiplier)

    category_factor = max(project.category_influence_factor, 0.0)
    predicted = exposure * in_store_conversion * order_conversion * category_factor

    index, weekday_index, weekend_index, holiday_lift = _weekly_profile(project)
    period_orders = {
        "weekday": predicted * weekday_index,
        "weekend": predicted * weekend_index,
        "holiday": predicted * holiday_lift,
    }

    return {
        "exposure": exposure,
        "location_factor": location_factor,
        "category_match_score": category_match,
        "in_store_conversion": in_store_conversion,
        "order_conversion": order_conversion,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "price_multiplier": price_multiplier,
        "effective_unit_price": effective_unit_price,
        "category_influence_factor": category_factor,
        "predicted_daily_orders": predicted,
        "weekly_index": {name: index[i] for i, name in enumerate(WEEKDAY_NAMES)},
        "fluctuation_curve": [predicted * value for value in index],
        "holiday_index": holiday_lift,
        "period_daily_orders": period_orders,
    }
