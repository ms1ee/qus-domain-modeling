"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity to platform subsidy)
"""

from __future__ import annotations

from typing import Any, Dict, List

from ..core.project_models import Project
from .stl import stl_decompose

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "transport hub": 1.25,
    "commercial": 1.20,
    "office": 1.15,
    "tourist": 1.10,
    "university": 1.05,
    "community": 1.00,
    "residential": 0.90,
}
BASE_ORDER_CONVERSION_RATE = 0.85

# Synthetic 4-week history used to derive weekday / weekend / holiday curves.
HISTORY_DAYS = 28
WEEKDAY_PATTERN = (0.90, 0.90, 0.92, 0.95, 1.10, 1.25, 1.20)  # Monday .. Sunday
HOLIDAY_DAYS = (5, 19)
HOLIDAY_MULTIPLIER = 1.40
PERIOD_TYPES = ("weekday", "weekend", "holiday")


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = (business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_EXPOSURE_FACTORS.items():
        if keyword in text:
            return factor
    return 1.0


def category_match_ratio(project: Project) -> float:
    """Proportion-weighted category influence (1.0 when all influence factors are 1.0)."""
    total = sum(project.categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(
        ratio * project.category_influence_factors.get(name, 1.0)
        for name, ratio in project.categories.items()
    )
    return weighted / total


def build_demand_curves(daily_orders: float) -> List[Dict[str, Any]]:
    """Generate order volume fluctuation curves for weekday, weekend and holiday periods."""
    raw: List[float] = []
    for day in range(HISTORY_DAYS):
        multiplier = HOLIDAY_MULTIPLIER if day in HOLIDAY_DAYS else 1.0
        raw.append(WEEKDAY_PATTERN[day % 7] * multiplier)
    mean_raw = sum(raw) / len(raw)
    history = [daily_orders * value / mean_raw for value in raw]

    decomposition = stl_decompose(history, period=7)
    fitted = [t + s for t, s in zip(decomposition["trend"], decomposition["seasonal"])]
    mean_history = sum(history) / len(history)

    groups: Dict[str, List[int]] = {"weekday": [], "weekend": [], "holiday": []}
    for day in range(HISTORY_DAYS):
        if day in HOLIDAY_DAYS:
            groups["holiday"].append(day)
        elif day % 7 >= 5:
            groups["weekend"].append(day)
        else:
            groups["weekday"].append(day)

    curves: List[Dict[str, Any]] = []
    for period_type in PERIOD_TYPES:
        days = groups[period_type]
        if period_type == "holiday":
            values = [history[d] for d in days]
        else:
            values = [fitted[d] for d in days]
        if days and mean_history > 0:
            ratio = (sum(values) / len(values)) / mean_history
        else:
            ratio = 1.0
        curves.append(
            {
                "period_type": period_type,
                "volume_fluctuation": float(ratio),
                "daily_orders": float(daily_orders * ratio),
            }
        )
    return curves


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Predict average daily orders and related forecast details for a project."""
    location_factor = location_exposure_factor(project.business_circle_type)
    exposure = max(0.0, project.daily_customers) * location_factor

    match_ratio = category_match_ratio(project)
    in_store_rate = clamp(project.conversion_rate * match_ratio, 0.0, 1.0)

    subsidy = clamp(project.platform_subsidy_rate, 0.0, 1.0)
    elasticity = max(0.0, project.price_elasticity_coefficient)
    demand_lift = 1.0 + elasticity * subsidy
    order_rate = clamp(BASE_ORDER_CONVERSION_RATE * demand_lift, 0.0, 1.0)

    base_orders = exposure * in_store_rate * order_rate
    predicted = base_orders * max(0.0, project.category_influence_factor)
    customer_unit_price = project.avg_item_price * (1.0 - subsidy)

    return {
        "exposure": float(exposure),
        "location_factor": float(location_factor),
        "in_store_conversion_rate": float(in_store_rate),
        "category_match_ratio": float(match_ratio),
        "order_conversion_rate": float(order_rate),
        "platform_subsidy_rate": float(subsidy),
        "price_elasticity_coefficient": float(elasticity),
        "demand_lift": float(demand_lift),
        "category_influence_factor": float(project.category_influence_factor),
        "customer_unit_price": float(customer_unit_price),
        "predicted_daily_orders": float(predicted),
        "demand_curves": build_demand_curves(predicted),
    }
