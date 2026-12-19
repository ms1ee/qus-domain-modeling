"""Order volume forecasting engine.

Conversion chain:
    exposure (location factor x daily traffic)
      -> in-store conversion (base conversion x category match factor)
      -> order conversion (base order conversion x subsidy volume multiplier)

Platform subsidies reduce the customer unit price; a price elasticity
coefficient converts the discount into a volume uplift.

The time-period fluctuation curves (weekday / weekend / holiday) are produced
by an STL-style decomposition: a centred 7-day moving-average trend is removed
from a daily calendar and the seasonal ratios are averaged per period type.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict

import pandas as pd

from ..core.project_models import Project

LOCATION_FACTORS: Dict[str, float] = {
    "transport hub": 1.30,
    "core commercial": 1.25,
    "tourist": 1.20,
    "office": 1.15,
    "university": 1.10,
    "community": 1.00,
    "suburban": 0.85,
    "residential": 0.90,
}
DEFAULT_LOCATION_FACTOR = 1.0

ORDER_CONVERSION_BASE = 0.85
MAX_ORDER_CONVERSION = 0.98
MAX_IN_STORE_CONVERSION = 0.95

# Monday .. Sunday relative order volume.
WEEKDAY_PATTERN = (0.90, 0.88, 0.92, 0.95, 1.10, 1.25, 1.20)
HOLIDAY_MULTIPLIER = 1.40

CALENDAR_START = date(2024, 1, 1)
CALENDAR_DAYS = 91
HOLIDAY_DATES = (
    date(2024, 1, 1),
    date(2024, 2, 10),
    date(2024, 2, 11),
    date(2024, 2, 12),
    date(2024, 2, 13),
    date(2024, 2, 14),
    date(2024, 2, 15),
    date(2024, 2, 16),
    date(2024, 2, 17),
    date(2024, 3, 8),
)
PERIOD_TYPES = ("weekday", "weekend", "holiday")


def get_location_factor(business_circle_type: str) -> float:
    """Return the exposure multiplier for a business district type."""
    key = (business_circle_type or "").strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def predict_exposure(project: Project) -> float:
    """Location-adjusted daily exposure (potential visitors per day)."""
    return project.daily_customers * get_location_factor(project.business_circle_type)


def category_match_factor(project: Project) -> float:
    """Weighted category influence multiplied by the global category factor."""
    total = sum(project.categories.values())
    if total <= 0:
        base = 1.0
    else:
        weighted = sum(
            ratio * project.category_influences.get(name, 1.0)
            for name, ratio in project.categories.items()
        )
        base = weighted / total
    return base * project.category_influence_factor


def predict_in_store_conversion(project: Project) -> float:
    """Share of exposed customers who enter the store."""
    return min(MAX_IN_STORE_CONVERSION, project.conversion_rate * category_match_factor(project))


def compute_price_sensitivity(project: Project) -> Dict[str, float]:
    """Customer unit price after subsidy and the resulting volume multiplier."""
    subsidy = project.subsidy_rate
    customer_unit_price = project.avg_item_price * (1.0 - subsidy)
    volume_multiplier = 1.0 + project.price_elasticity * subsidy
    return {
        "subsidy_rate": subsidy,
        "customer_unit_price": customer_unit_price,
        "volume_multiplier": volume_multiplier,
    }


def predict_order_conversion(project: Project) -> float:
    """Share of in-store customers who place an order, adjusted for price sensitivity."""
    multiplier = compute_price_sensitivity(project)["volume_multiplier"]
    return min(MAX_ORDER_CONVERSION, ORDER_CONVERSION_BASE * multiplier)


def _period_label(day: pd.Timestamp, holidays: set) -> str:
    if day in holidays:
        return "holiday"
    return "weekend" if day.weekday() >= 5 else "weekday"


def decompose_order_volume(average_daily_orders: float) -> Dict[str, Dict[str, float]]:
    """Generate order volume fluctuation curves for weekday, weekend and holiday periods."""
    holidays = {pd.Timestamp(day) for day in HOLIDAY_DATES}
    index = pd.date_range(start=pd.Timestamp(CALENDAR_START), periods=CALENDAR_DAYS, freq="D")
    labels = pd.Series([_period_label(ts, holidays) for ts in index], index=index)

    values = []
    for ts in index:
        factor = WEEKDAY_PATTERN[ts.weekday()]
        if ts in holidays:
            factor *= HOLIDAY_MULTIPLIER
        values.append(float(average_daily_orders) * factor)
    series = pd.Series(values, index=index, dtype=float)

    # STL-style decomposition: trend via centred 7-day moving average,
    # seasonal/irregular ratio = observed / trend.
    trend = series.rolling(window=7, center=True, min_periods=1).mean()
    seasonal_ratio = series / trend
    period_means = seasonal_ratio.groupby(labels).mean()
    overall = float(seasonal_ratio.mean())

    result: Dict[str, Dict[str, float]] = {}
    for period in PERIOD_TYPES:
        raw = float(period_means.get(period, 1.0))
        fluctuation = raw / overall if overall > 0 else 1.0
        result[period] = {
            "volume_fluctuation": fluctuation,
            "daily_orders": float(average_daily_orders) * fluctuation,
        }
    return result


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Run the two-tier conversion model and return the forecast details.

    Returned keys include "daily_orders" (average daily order volume),
    "customer_unit_price" (after subsidy) and "time_periods".
    """
    exposure = predict_exposure(project)
    location = get_location_factor(project.business_circle_type)
    category_match = category_match_factor(project)
    in_store = predict_in_store_conversion(project)
    sensitivity = compute_price_sensitivity(project)
    order_conversion = predict_order_conversion(project)
    daily_orders = exposure * in_store * order_conversion

    return {
        "exposure": exposure,
        "location_factor": location,
        "category_match_factor": category_match,
        "in_store_conversion_rate": in_store,
        "order_conversion_rate": order_conversion,
        "subsidy_rate": sensitivity["subsidy_rate"],
        "price_elasticity": project.price_elasticity,
        "volume_multiplier": sensitivity["volume_multiplier"],
        "customer_unit_price": sensitivity["customer_unit_price"],
        "daily_orders": daily_orders,
        "time_periods": decompose_order_volume(daily_orders),
    }
