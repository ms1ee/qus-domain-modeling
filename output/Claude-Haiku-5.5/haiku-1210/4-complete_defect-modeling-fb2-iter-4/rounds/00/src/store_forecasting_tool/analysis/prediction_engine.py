"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor x traffic)
      -> in-store conversion (category match)
      -> order conversion (price sensitivity under platform subsidies)
followed by a category influence factor and STL-based fluctuation curves.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List

from ..core.project_models import Project
from .stl import stl_decompose

DEFAULT_SUBSIDY_RATE: float = 0.05
DEFAULT_PRICE_ELASTICITY: float = 1.5
DEFAULT_CATEGORY_INFLUENCE: float = 1.0

IN_STORE_BASE_RATE: float = 0.40
DAYS_PER_MONTH: int = 30
HOLIDAY_MULTIPLIER: float = 1.25
HOLIDAY_DAYS: tuple = (9, 10)  # day indices inside the 28-day reference window
SERIES_DAYS: int = 28
DAY_LABELS: List[str] = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAY_PROFILE: List[float] = [0.92, 0.90, 0.94, 1.00, 1.08, 1.22, 1.14]

LOCATION_FACTORS: Dict[str, float] = {
    "transport hub": 1.20,
    "tourist": 1.15,
    "mall": 1.15,
    "office": 1.10,
    "commercial": 1.05,
    "university": 1.00,
    "campus": 1.00,
    "community": 0.95,
    "residential": 0.90,
    "industrial": 0.85,
}


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = (business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in text:
            return factor
    return 1.0


def category_match_score(categories: Dict[str, float]) -> float:
    """In-store conversion multiplier in [0.6, 1.0] based on category balance.

    A well-balanced category composition (high evenness) matches more
    customer needs and therefore converts more passers-by into in-store visitors.
    """
    values = [max(0.0, float(v)) for v in categories.values()]
    values = [v for v in values if v > 0]
    total = sum(values)
    if len(values) <= 1 or total <= 0:
        return 0.6
    probabilities = [v / total for v in values]
    entropy = -sum(p * math.log(p) for p in probabilities)
    evenness = entropy / math.log(len(probabilities))
    return 0.6 + 0.4 * evenness


def _validate_parameters(subsidy_rate: float, price_elasticity: float,
                         category_influence_factor: float) -> None:
    if not 0.0 <= subsidy_rate < 0.9:
        raise ValueError("subsidy_rate must be in [0, 0.9)")
    if price_elasticity < 0.0:
        raise ValueError("price_elasticity must be non-negative")
    if category_influence_factor < 0.0:
        raise ValueError("category_influence_factor must be non-negative")


def _zero_curves() -> Dict[str, Dict[str, List[Any]]]:
    return {
        "weekday": {"labels": DAY_LABELS[:5], "values": [0.0] * 5},
        "weekend": {"labels": DAY_LABELS[5:], "values": [0.0] * 2},
        "holiday": {
            "labels": [f"Holiday {k + 1}" for k in range(len(HOLIDAY_DAYS))],
            "values": [0.0] * len(HOLIDAY_DAYS),
        },
    }


def _fluctuation_curves(base_orders: float) -> Dict[str, Dict[str, List[Any]]]:
    """Generate weekday, weekend and holiday order volume curves via STL."""
    if base_orders <= 0:
        return _zero_curves()

    mean_profile = sum(WEEKDAY_PROFILE) / len(WEEKDAY_PROFILE)
    profile = [p / mean_profile for p in WEEKDAY_PROFILE]
    holiday_set = set(HOLIDAY_DAYS)

    series = []
    for i in range(SERIES_DAYS):
        value = base_orders * profile[i % 7]
        if i in holiday_set:
            value *= HOLIDAY_MULTIPLIER
        series.append(value)

    components = stl_decompose(series, period=7)
    adjusted = [t + s for t, s in zip(components["trend"], components["seasonal"])]

    def mean_for_weekday(day: int) -> float:
        samples = [adjusted[i] for i in range(SERIES_DAYS)
                   if i % 7 == day and i not in holiday_set]
        return sum(samples) / len(samples) if samples else 0.0

    weekday_values = [round(mean_for_weekday(d), 2) for d in range(5)]
    weekend_values = [round(mean_for_weekday(d), 2) for d in (5, 6)]
    holiday_values = [round(adjusted[i], 2) for i in sorted(holiday_set)]
    holiday_labels = [f"Holiday {k + 1} ({DAY_LABELS[i % 7]})"
                      for k, i in enumerate(sorted(holiday_set))]

    return {
        "weekday": {"labels": DAY_LABELS[:5], "values": weekday_values},
        "weekend": {"labels": DAY_LABELS[5:], "values": weekend_values},
        "holiday": {"labels": holiday_labels, "values": holiday_values},
    }


def predict_with_parameters(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE,
) -> Dict[str, Any]:
    """Forecast order volumes with explicit forecasting parameters."""
    _validate_parameters(subsidy_rate, price_elasticity, category_influence_factor)

    loc_factor = location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * loc_factor

    match_score = category_match_score(project.categories)
    in_store = exposure * IN_STORE_BASE_RATE * match_score

    price_ratio = 1.0 - subsidy_rate
    effective_price = float(project.avg_item_price) * price_ratio
    # Constant-elasticity demand: Q ~ P^(-e); a subsidy lowers the price and raises demand.
    demand_multiplier = price_ratio ** (-price_elasticity)
    order_conversion = min(1.0, max(0.0, float(project.conversion_rate) * demand_multiplier))

    average_orders = in_store * order_conversion * category_influence_factor
    curves = _fluctuation_curves(average_orders)

    return {
        "location_factor": loc_factor,
        "exposure_customers": exposure,
        "category_match": match_score,
        "in_store_customers": in_store,
        "order_conversion_rate": order_conversion,
        "demand_multiplier": demand_multiplier,
        "subsidy_rate": subsidy_rate,
        "effective_unit_price": effective_price,
        "category_influence_factor": category_influence_factor,
        "average_daily_orders": average_orders,
        "conversion_stages": [
            {"stage": "exposure", "rate": loc_factor},
            {"stage": "in_store_conversion", "rate": IN_STORE_BASE_RATE * match_score},
            {"stage": "order_conversion", "rate": order_conversion},
        ],
        "forecast_parameters": {
            "subsidy_rate": subsidy_rate,
            "price_elasticity": price_elasticity,
            "category_influence_factor": category_influence_factor,
        },
        "fluctuation_curves": curves,
    }


def predict_daily_orders(project: Project) -> dict:
    """Forecast daily order volume using the default forecasting parameters."""
    return predict_with_parameters(project)
