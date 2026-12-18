"""Order volume forecasting engine.

Three-tier conversion chain:
  exposure prediction (location factors)
  -> in-store conversion rate (category match)
  -> order conversion rate (price sensitivity to platform subsidy)
Fluctuation curves for weekday, weekend and holiday periods are derived from an
STL decomposition of a synthetic hourly order history.
"""

from __future__ import annotations

import random
from typing import Dict, List

from ..core.project_models import Project
from .time_series import average_cycle_profile

BASE_EXPOSURE_RATE = 0.60
MAX_EXPOSURE_RATE = 0.95
BASE_ORDER_CONVERSION_RATE = 0.80
MAX_ORDER_CONVERSION_RATE = 0.98

OPERATING_SLOTS = (
    "10:00", "11:00", "12:00", "13:00", "14:00", "15:00",
    "16:00", "17:00", "18:00", "19:00", "20:00", "21:00",
)
HISTORICAL_HOURLY_WEIGHTS = (0.45, 0.90, 1.50, 1.30, 0.70, 0.55, 0.60, 1.00, 1.35, 1.50, 1.10, 0.60)
WEEKDAY_FACTORS = (0.92, 0.95, 0.97, 1.00, 1.08, 1.20, 1.15)  # Monday .. Sunday
HISTORY_DAYS = 28
DAY_TYPE_MULTIPLIERS = (("weekday", 1.00), ("weekend", 1.20), ("holiday", 1.35))

LOCATION_FACTORS = {
    "commercial_center": 1.15,
    "business_district": 1.10,
    "transport_hub": 1.10,
    "office": 1.05,
    "university": 1.00,
    "tourist": 1.00,
    "residential": 0.90,
    "community": 0.85,
}


def _location_factor(business_circle_type: str) -> float:
    key = business_circle_type.strip().lower().replace(" ", "_")
    return LOCATION_FACTORS.get(key, 1.0)


def _normalized_category_shares(categories: Dict[str, float]) -> List[float]:
    cleaned = [max(value, 0.0) for value in categories.values()]
    total = sum(cleaned)
    if total <= 0:
        return []
    return [value / total for value in cleaned]


def _synthetic_hourly_history(days: int = HISTORY_DAYS, seed: int = 20240101) -> List[float]:
    rng = random.Random(seed)
    history: List[float] = []
    for day in range(days):
        day_factor = WEEKDAY_FACTORS[day % 7]
        for weight in HISTORICAL_HOURLY_WEIGHTS:
            history.append(weight * day_factor * rng.uniform(0.97, 1.03))
    return history


def hourly_shares() -> List[float]:
    """Share of the daily order volume falling in each operating slot (sums to 1)."""
    profile = average_cycle_profile(_synthetic_hourly_history(), len(OPERATING_SLOTS))
    profile = [max(value, 0.0) for value in profile]
    total = sum(profile)
    if total <= 0:
        return [1.0 / len(OPERATING_SLOTS)] * len(OPERATING_SLOTS)
    return [value / total for value in profile]


def build_fluctuation_curves(daily_orders: float) -> List[Dict[str, object]]:
    """Order volume curves per period type (weekday / weekend / holiday) and time point."""
    shares = hourly_shares()
    curves: List[Dict[str, object]] = []
    for period_type, multiplier in DAY_TYPE_MULTIPLIERS:
        for slot, share in zip(OPERATING_SLOTS, shares):
            curves.append(
                {
                    "period_type": period_type,
                    "time_point": slot,
                    "order_volume": round(daily_orders * multiplier * share, 4),
                }
            )
    return curves


def predict_daily_orders(project: Project) -> Dict:
    """Forecast average daily orders and related conversion-chain metrics."""
    model = project.forecast_model

    location_factor = _location_factor(project.business_circle_type)
    exposure_rate = min(MAX_EXPOSURE_RATE, BASE_EXPOSURE_RATE * location_factor)

    shares = _normalized_category_shares(project.categories)
    diversity_index = 1.0 - sum(share * share for share in shares) if shares else 0.0
    category_match_factor = min(1.2, max(0.8, 0.9 + 0.3 * diversity_index))
    in_store_conversion_rate = min(1.0, project.conversion_rate * category_match_factor)

    subsidy = model.platform_subsidy_rate
    elasticity = model.price_elasticity_coefficient
    # Price falls by the subsidy rate; demand rises by elasticity * price change.
    demand_uplift = 1.0 + elasticity * subsidy
    order_conversion_rate = min(MAX_ORDER_CONVERSION_RATE, BASE_ORDER_CONVERSION_RATE * demand_uplift)
    effective_unit_price = project.avg_item_price * (1.0 - subsidy)

    category_factor = model.category_influence_factor
    predicted_daily_orders = (
        project.daily_customers
        * exposure_rate
        * in_store_conversion_rate
        * order_conversion_rate
        * category_factor
    )

    return {
        "location_factor": location_factor,
        "exposure_rate": exposure_rate,
        "diversity_index": diversity_index,
        "category_match_factor": category_match_factor,
        "in_store_conversion_rate": in_store_conversion_rate,
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "demand_uplift": demand_uplift,
        "order_conversion_rate": order_conversion_rate,
        "category_influence_factor": category_factor,
        "effective_unit_price": effective_unit_price,
        "predicted_daily_orders": predicted_daily_orders,
        "fluctuation_curves": build_fluctuation_curves(predicted_daily_orders),
    }
