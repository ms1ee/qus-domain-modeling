"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure rate (location factors)
    -> in-store conversion rate (category match, scaled by the category influence factor)
    -> order conversion rate (price sensitivity under platform subsidies)

Daily order volume is then decomposed with an STL-style algorithm to produce
weekday, weekend and holiday volume curves.
"""

from __future__ import annotations

import numpy as np

from ..core.project_models import Project
from .stl import stl_decompose

FORECAST_CYCLE_WEEKS = 8
DAYS_PER_WEEK = 7
# Relative demand by day of week, index 0 = Monday.
DAY_OF_WEEK_FACTORS = (0.92, 0.94, 0.96, 0.98, 1.08, 1.20, 1.12)
DAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_INDICES = (0, 1, 2, 3, 4)
WEEKEND_INDICES = (5, 6)
# A three-day holiday inside the synthetic history (day 0 is a Monday).
HOLIDAY_DAYS = (20, 21, 22)
HOLIDAY_UPLIFT = 1.25

EXPOSURE_BY_BUSINESS_CIRCLE: dict[str, float] = {
    "core commercial": 0.42,
    "commercial street": 0.38,
    "transport hub": 0.45,
    "office": 0.36,
    "campus": 0.33,
    "tourist": 0.35,
    "residential": 0.28,
    "mixed": 0.32,
}
DEFAULT_EXPOSURE_RATE = 0.30
TIER_ONE_CITIES = {"beijing", "shanghai", "guangzhou", "shenzhen"}
TIER_ONE_CITY_BONUS = 1.05

IN_STORE_BASE_RATE = 0.55
IN_STORE_DIVERSITY_WEIGHT = 0.45


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def estimate_exposure_rate(project: Project) -> float:
    """Exposure rate from the business district type and city tier."""
    key = project.business_circle_type.strip().lower()
    base = EXPOSURE_BY_BUSINESS_CIRCLE.get(key, DEFAULT_EXPOSURE_RATE)
    city_factor = TIER_ONE_CITY_BONUS if project.city.strip().lower() in TIER_ONE_CITIES else 1.0
    return _clamp(base * city_factor)


def category_match_score(categories: dict[str, float]) -> float:
    """Category diversity score in [0, 1] based on the Herfindahl index of proportions."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    count = len(values)
    if count <= 1:
        return 0.0
    total = sum(values)
    shares = [v / total for v in values]
    concentration = sum(share * share for share in shares)
    diversity = (1.0 - concentration) / (1.0 - 1.0 / count)
    return _clamp(diversity)


def estimate_in_store_conversion(project: Project) -> float:
    """In-store conversion from category match, scaled by the category influence factor."""
    match = category_match_score(project.categories)
    base = IN_STORE_BASE_RATE + IN_STORE_DIVERSITY_WEIGHT * match
    return _clamp(base * project.category_influence_factor)


def subsidized_unit_price(project: Project) -> float:
    """Customer unit price after the platform subsidy."""
    return max(0.0, project.avg_item_price * (1.0 - project.subsidy_rate))


def estimate_order_conversion(project: Project) -> float:
    """Order conversion rate lifted by price elasticity times the subsidy-driven price cut."""
    lift = project.price_elasticity * project.subsidy_rate
    return _clamp(project.conversion_rate * (1.0 + lift))


def build_volume_curves(base_daily_orders: float) -> tuple[list[dict], list[float]]:
    """Generate weekday, weekend and holiday volume curves with STL decomposition.

    Returns (curves, weekly_profile) where ``curves`` is a list of VolumeCurve-like dicts
    and ``weekly_profile`` holds the forecast for Monday..Sunday.
    """
    total_days = FORECAST_CYCLE_WEEKS * DAYS_PER_WEEK
    factors = np.asarray(DAY_OF_WEEK_FACTORS, dtype=float)
    history = np.array(
        [
            base_daily_orders
            * factors[day % DAYS_PER_WEEK]
            * (HOLIDAY_UPLIFT if day in HOLIDAY_DAYS else 1.0)
            for day in range(total_days)
        ],
        dtype=float,
    )
    decomposition = stl_decompose(history, period=DAYS_PER_WEEK)
    profile = decomposition["seasonal_profile"]

    weekly_profile = [float(base_daily_orders + profile[p]) for p in range(DAYS_PER_WEEK)]
    weekday_values = [round(weekly_profile[p], 2) for p in WEEKDAY_INDICES]
    weekend_values = [round(weekly_profile[p], 2) for p in WEEKEND_INDICES]
    holiday_values = [
        round(float(history[day] - profile[day % DAYS_PER_WEEK]), 2) for day in HOLIDAY_DAYS
    ]

    curves = [
        {
            "period_type": "weekday",
            "decomposition_method": "STL",
            "labels": [DAY_LABELS[p] for p in WEEKDAY_INDICES],
            "values": weekday_values,
        },
        {
            "period_type": "weekend",
            "decomposition_method": "STL",
            "labels": [DAY_LABELS[p] for p in WEEKEND_INDICES],
            "values": weekend_values,
        },
        {
            "period_type": "holiday",
            "decomposition_method": "STL",
            "labels": [f"Holiday day {i + 1}" for i in range(len(HOLIDAY_DAYS))],
            "values": holiday_values,
        },
    ]
    return curves, weekly_profile


def predict_daily_orders(project: Project) -> dict:
    """Run the three-tier conversion chain and the STL volume curves for a project.

    Returned keys include ``average_daily_orders`` (the forecast used by the cost analysis),
    ``customer_unit_price`` (subsidy-adjusted unit price) and ``volume_curves``.
    """
    exposure = estimate_exposure_rate(project)
    in_store = estimate_in_store_conversion(project)
    order_conversion = estimate_order_conversion(project)
    base_orders = max(0.0, float(project.daily_customers)) * exposure * in_store * order_conversion

    curves, weekly_profile = build_volume_curves(base_orders)

    return {
        "average_daily_orders": float(base_orders),
        "exposure_rate": float(exposure),
        "category_match_score": float(category_match_score(project.categories)),
        "in_store_conversion_rate": float(in_store),
        "order_conversion_rate": float(order_conversion),
        "category_influence_factor": float(project.category_influence_factor),
        "subsidy_rate": float(project.subsidy_rate),
        "price_elasticity": float(project.price_elasticity),
        "original_unit_price": float(project.avg_item_price),
        "customer_unit_price": float(subsidized_unit_price(project)),
        "weekly_profile": weekly_profile,
        "volume_curves": curves,
        "decomposition_method": "STL",
    }
