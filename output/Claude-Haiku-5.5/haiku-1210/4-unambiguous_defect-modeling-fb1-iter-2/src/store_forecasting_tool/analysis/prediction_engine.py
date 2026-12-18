"""Three-stage order volume forecasting engine with STL-based fluctuation curves.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).
"""
from __future__ import annotations

import math
import random
from typing import Any

from ..core.project_models import Project
from .stl import stl_decompose

LOCATION_EXPOSURE_FACTORS: dict[str, float] = {
    "core commercial": 1.25,
    "transport hub": 1.20,
    "shopping mall": 1.15,
    "office": 1.10,
    "tourist": 1.10,
    "residential": 1.00,
    "campus": 0.95,
    "community": 0.95,
}
DEFAULT_LOCATION_FACTOR: float = 1.0

BASE_ORDER_CONVERSION_RATE: float = 0.60
MAX_ORDER_CONVERSION_RATE: float = 0.95
CATEGORY_BASE_MATCH: float = 0.70
CATEGORY_DIVERSITY_WEIGHT: float = 0.30
SUBSIDY_RATE_LIMIT: float = 0.50

SIMULATION_DAYS: int = 91
SEASONAL_PERIOD: int = 7
WEEKDAY_NAMES: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_PATTERN: tuple[float, ...] = (0.92, 0.90, 0.93, 0.95, 1.05, 1.18, 1.12)
HOLIDAY_CYCLE_DAYS: int = 28
HOLIDAY_OFFSETS: tuple[int, ...] = (0, 1, 2)
HOLIDAY_UPLIFT: float = 1.35
DAILY_TREND_GROWTH: float = 0.001
NOISE_AMPLITUDE: float = 0.03
RANDOM_SEED: int = 20240101


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = (business_circle_type or "").strip().lower()
    if key in LOCATION_EXPOSURE_FACTORS:
        return LOCATION_EXPOSURE_FACTORS[key]
    for name, factor in LOCATION_EXPOSURE_FACTORS.items():
        if name in key:
            return factor
    return DEFAULT_LOCATION_FACTOR


def calculate_category_match(categories: dict[str, float], influence_factor: float) -> float:
    """Category match from the diversity (normalised entropy) of the category mix."""
    positive = [value for value in categories.values() if value > 0]
    total = sum(positive)
    if len(positive) <= 1 or total <= 0:
        diversity = 0.0
    else:
        shares = [value / total for value in positive]
        entropy = -sum(share * math.log(share) for share in shares)
        diversity = entropy / math.log(len(shares))
    return (CATEGORY_BASE_MATCH + CATEGORY_DIVERSITY_WEIGHT * diversity) * influence_factor


def build_order_volume_curves(base_orders: float) -> dict[str, Any]:
    """Generate weekday / weekend / holiday order fluctuation curves with STL.

    A deterministic synthetic daily series (weekly pattern, holiday uplift, slight
    growth and bounded noise) is decomposed with STL; the fitted values
    (trend + seasonal) are rescaled so that their mean equals ``base_orders``.
    """
    base = max(0.0, float(base_orders))
    rng = random.Random(RANDOM_SEED)
    pattern_mean = sum(WEEKDAY_PATTERN) / len(WEEKDAY_PATTERN)

    raw: list[float] = []
    day_types: list[str] = []
    weekdays: list[int] = []
    for day in range(SIMULATION_DAYS):
        dow = day % 7
        is_holiday = (day % HOLIDAY_CYCLE_DAYS) in HOLIDAY_OFFSETS
        factor = WEEKDAY_PATTERN[dow] / pattern_mean
        if is_holiday:
            factor *= HOLIDAY_UPLIFT
        growth = 1.0 + DAILY_TREND_GROWTH * day
        noise = 1.0 + rng.uniform(-NOISE_AMPLITUDE, NOISE_AMPLITUDE)
        raw.append(base * factor * growth * noise)
        if is_holiday:
            day_types.append("holiday")
        elif dow >= 5:
            day_types.append("weekend")
        else:
            day_types.append("weekday")
        weekdays.append(dow)

    decomposition = stl_decompose(raw, period=SEASONAL_PERIOD)
    fitted = [
        max(0.0, decomposition.trend[i] + decomposition.seasonal[i])
        for i in range(SIMULATION_DAYS)
    ]
    fitted_mean = sum(fitted) / SIMULATION_DAYS
    scale = base / fitted_mean if fitted_mean > 0 else 0.0
    fitted = [value * scale for value in fitted]

    groups: dict[str, list[float]] = {"weekday": [], "weekend": [], "holiday": []}
    profile: dict[str, list[float]] = {name: [] for name in WEEKDAY_NAMES}
    for index, value in enumerate(fitted):
        groups[day_types[index]].append(value)
        profile[WEEKDAY_NAMES[weekdays[index]]].append(value)

    curves = {
        name: (sum(values) / len(values) if values else base)
        for name, values in groups.items()
    }
    weekly = {
        name: (sum(values) / len(values) if values else base)
        for name, values in profile.items()
    }
    return {"period_order_curves": curves, "weekday_profile": weekly}


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and related forecast indicators for a project."""
    subsidy = _clamp(float(project.platform_subsidy_rate), 0.0, SUBSIDY_RATE_LIMIT)
    elasticity = max(0.0, float(project.price_elasticity_coefficient))
    influence = max(0.0, float(project.category_influence_factor))

    # Stage 1: exposure from location factors
    location_factor = get_location_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * location_factor

    # Stage 2: in-store conversion from category match
    category_match = calculate_category_match(project.categories, influence)
    in_store_rate = _clamp(float(project.conversion_rate) * category_match, 0.0, 1.0)

    # Stage 3: order conversion from price sensitivity to the subsidised price
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)
    price_uplift = elasticity * subsidy
    order_rate = _clamp(
        BASE_ORDER_CONVERSION_RATE * (1.0 + price_uplift), 0.0, MAX_ORDER_CONVERSION_RATE
    )

    predicted = exposure * in_store_rate * order_rate
    curves = build_order_volume_curves(predicted)

    return {
        "exposure_volume": exposure,
        "location_factor": location_factor,
        "category_influence_factor": influence,
        "category_match": category_match,
        "in_store_conversion_rate": in_store_rate,
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "customer_unit_price": customer_unit_price,
        "order_conversion_rate": order_rate,
        "predicted_daily_orders": predicted,
        "period_order_curves": curves["period_order_curves"],
        "weekday_profile": curves["weekday_profile"],
        "decomposition_method": "STL (period=7)",
    }
