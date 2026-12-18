"""Order volume forecasting.

Chain: exposure (location factors) -> in-store conversion (category match)
       -> order conversion (price sensitivity to platform subsidy).
Day-type fluctuation curves (weekday / weekend / holiday) come from STL decomposition.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Tuple

from ..core.validators import CATEGORY_BENCHMARK_MIX
from .time_series import day_type_multipliers

BASE_EXPOSURE_RATE = 0.60          # share of passing traffic exposed to the store
BASE_IN_STORE_CONVERSION = 0.35    # exposed customers entering the store before category match

LOCATION_FACTORS: Dict[str, float] = {
    "office": 1.10,
    "residential": 1.00,
    "campus": 1.05,
    "mall": 1.20,
    "tourist": 0.90,
    "community": 0.95,
}
TIER_ONE_CITIES = {"beijing", "shanghai", "guangzhou", "shenzhen"}
TIER_ONE_CITY_FACTOR = 1.10

WEEKEND_LIFT: Dict[str, float] = {
    "office": 0.85,
    "residential": 1.10,
    "campus": 0.95,
    "mall": 1.25,
    "tourist": 1.40,
    "community": 1.05,
}
DEFAULT_WEEKEND_LIFT = 1.10
HOLIDAY_LIFT = 1.50

SIMULATION_START = date(2024, 1, 1)
SIMULATION_WEEKS = 8
SIMULATION_HOLIDAYS = frozenset({date(2024, 1, 1), date(2024, 2, 10), date(2024, 2, 11), date(2024, 2, 12)})

TIME_SLOTS = (
    ("07:00-09:00", 0.08),
    ("09:00-11:00", 0.12),
    ("11:00-13:00", 0.25),
    ("13:00-17:00", 0.12),
    ("17:00-19:00", 0.13),
    ("19:00-21:00", 0.22),
    ("21:00-23:00", 0.08),
)


def location_factor(project) -> float:
    circle = LOCATION_FACTORS.get(str(project.business_circle_type).lower(), 1.0)
    tier = TIER_ONE_CITY_FACTOR if str(project.city).lower() in TIER_ONE_CITIES else 1.0
    return circle * tier


def category_match_score(categories: Dict[str, float]) -> float:
    """1.0 when the category mix equals the benchmark mix, decreasing with deviation."""
    keys = set(categories) | set(CATEGORY_BENCHMARK_MIX)
    deviation = sum(abs(categories.get(k, 0.0) - CATEGORY_BENCHMARK_MIX.get(k, 0.0)) for k in keys)
    return max(0.5, min(1.0, 1.0 - 0.5 * deviation))


def _simulate_order_history(base_orders: float, circle_type: str) -> Tuple[List[date], List[float]]:
    """Build an 8-week daily order history from the location's weekly profile."""
    weekend_lift = WEEKEND_LIFT.get(str(circle_type).lower(), DEFAULT_WEEKEND_LIFT)
    dates: List[date] = []
    values: List[float] = []
    for offset in range(SIMULATION_WEEKS * 7):
        day = SIMULATION_START + timedelta(days=offset)
        if day in SIMULATION_HOLIDAYS:
            factor = HOLIDAY_LIFT
        elif day.weekday() >= 5:
            factor = weekend_lift
        else:
            factor = 1.0
        dates.append(day)
        values.append(base_orders * factor)
    return dates, values


def predict_daily_orders(project) -> Dict[str, Any]:
    """Predict average daily orders and fluctuation curves for a project."""
    loc_factor = location_factor(project)
    exposure_rate = min(1.0, BASE_EXPOSURE_RATE * loc_factor)
    exposure_volume = project.daily_customers * exposure_rate

    match_score = category_match_score(project.categories)
    in_store_rate = BASE_IN_STORE_CONVERSION * match_score
    in_store_visitors = exposure_volume * in_store_rate

    # Subsidy lowers the customer unit price; demand responds through price elasticity.
    demand_uplift = 1.0 + project.price_elasticity * project.subsidy_rate
    order_rate = min(1.0, project.conversion_rate * demand_uplift)
    base_orders = in_store_visitors * order_rate
    predicted = base_orders * project.category_influence

    dates, values = _simulate_order_history(predicted, project.business_circle_type)
    multipliers = day_type_multipliers(dates, values, SIMULATION_HOLIDAYS)

    curves: Dict[str, Dict[str, float]] = {}
    for day_type, mult in multipliers.items():
        day_orders = predicted * mult
        curves[day_type] = {slot: round(day_orders * share, 2) for slot, share in TIME_SLOTS}

    return {
        "location_factor": loc_factor,
        "exposure_rate": exposure_rate,
        "exposure_volume": exposure_volume,
        "category_match_score": match_score,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "order_conversion_rate": order_rate,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "demand_uplift_factor": demand_uplift,
        "subsidized_unit_price": project.avg_item_price * (1.0 - project.subsidy_rate),
        "category_influence": project.category_influence,
        "base_daily_orders": base_orders,
        "predicted_daily_orders": predicted,
        "day_type_multipliers": multipliers,
        "time_slots": [slot for slot, _ in TIME_SLOTS],
        "period_curves": curves,
    }
