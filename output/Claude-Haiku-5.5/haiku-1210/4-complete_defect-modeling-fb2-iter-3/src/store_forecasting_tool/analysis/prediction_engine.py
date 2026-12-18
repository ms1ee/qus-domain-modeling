"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity with platform subsidy).
"""

from __future__ import annotations

from typing import Dict, List, Mapping, Tuple

from ..config import (
    BASE_ORDER_CONVERSION_RATE,
    BUSINESS_CIRCLE_EXPOSURE_FACTORS,
    CATEGORY_MATCH_BASE,
    CATEGORY_MATCH_RANGE,
    DEFAULT_LOCATION_EXPOSURE_FACTOR,
    HOLIDAY_DAY_INDICES,
    HOLIDAY_DEMAND_LIFT,
    SIMULATION_WEEKS,
    WEEKDAY_DEMAND_PROFILE,
)
from ..core.project_models import Project
from .stl import stl_decompose


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def get_location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier for the business district type."""
    key = (business_circle_type or "").strip().lower()
    return BUSINESS_CIRCLE_EXPOSURE_FACTORS.get(key, DEFAULT_LOCATION_EXPOSURE_FACTOR)


def calculate_exposure(project: Project) -> float:
    """Step 1: number of customers exposed to the store per day."""
    return max(0.0, project.daily_customers) * get_location_exposure_factor(project.business_circle_type)


def calculate_category_match(categories: Mapping[str, float]) -> float:
    """Category match score based on category diversity (1 - HHI)."""
    positive = {k: v for k, v in categories.items() if v > 0}
    total = sum(positive.values())
    if total <= 0:
        return CATEGORY_MATCH_BASE
    hhi = sum((v / total) ** 2 for v in positive.values())
    diversity = 1.0 - hhi
    return CATEGORY_MATCH_BASE + CATEGORY_MATCH_RANGE * diversity


def calculate_in_store_conversion(project: Project, category_match: float) -> float:
    """Step 2: share of exposed customers entering the store."""
    return _clamp(project.conversion_rate * category_match)


def calculate_order_conversion(project: Project) -> Tuple[float, float]:
    """Step 3: order conversion rate and the subsidy-adjusted unit price.

    The platform subsidy lowers the customer unit price by ``subsidy_rate``;
    the price elasticity coefficient converts that drop into a demand lift.
    """
    subsidy = _clamp(project.platform_subsidy_rate, 0.0, 0.99)
    elasticity = max(0.0, project.price_elasticity)
    demand_lift = 1.0 + elasticity * subsidy
    order_rate = _clamp(BASE_ORDER_CONVERSION_RATE * demand_lift)
    adjusted_price = project.avg_item_price * (1.0 - subsidy)
    return order_rate, adjusted_price


def _simulate_demand_series(base_orders: float) -> List[float]:
    days = SIMULATION_WEEKS * 7
    series: List[float] = []
    for day in range(days):
        factor = WEEKDAY_DEMAND_PROFILE[day % 7]
        if day in HOLIDAY_DAY_INDICES:
            factor *= HOLIDAY_DEMAND_LIFT
        series.append(base_orders * factor)
    return series


def build_fluctuation_curves(base_orders: float) -> Tuple[Dict[str, List[float]], List[float], float]:
    """Decompose simulated demand with STL to get weekday / weekend / holiday curves."""
    series = _simulate_demand_series(base_orders)
    decomposition = stl_decompose(series, period=7)
    level = sum(series) / len(series) if series else 0.0
    seasonal_week = decomposition["seasonal"][:7]
    if level > 0:
        weekday_factors = [max(0.0, (level + s) / level) for s in seasonal_week]
    else:
        weekday_factors = [1.0] * 7

    holiday_days = sorted(d for d in HOLIDAY_DAY_INDICES if d < len(series))
    ratios = []
    for day in holiday_days:
        expected = level * weekday_factors[day % 7]
        if expected > 0:
            ratios.append(series[day] / expected)
    holiday_factor = sum(ratios) / len(ratios) if ratios else 1.0

    curves = {
        "weekday": [round(base_orders * weekday_factors[i], 4) for i in range(5)],
        "weekend": [round(base_orders * weekday_factors[i], 4) for i in (5, 6)],
        "holiday": [round(base_orders * holiday_factor * weekday_factors[d % 7], 4) for d in holiday_days],
    }
    return curves, weekday_factors, holiday_factor


def predict_daily_orders(project: Project) -> Dict[str, object]:
    """Forecast average daily orders and fluctuation curves for a project."""
    exposure = calculate_exposure(project)
    category_match = calculate_category_match(project.normalized_categories())
    in_store_rate = calculate_in_store_conversion(project, category_match)
    order_rate, adjusted_price = calculate_order_conversion(project)
    influence = max(0.0, project.category_influence_factor)

    predicted = exposure * in_store_rate * order_rate * influence
    curves, weekday_factors, holiday_factor = build_fluctuation_curves(predicted)

    return {
        "exposure_factor": get_location_exposure_factor(project.business_circle_type),
        "exposure": exposure,
        "category_match": category_match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "platform_subsidy_rate": project.platform_subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence_factor": project.category_influence_factor,
        "original_unit_price": project.avg_item_price,
        "adjusted_unit_price": adjusted_price,
        "predicted_daily_orders": predicted,
        "weekday_factors": weekday_factors,
        "holiday_factor": holiday_factor,
        "fluctuation_curves": curves,
    }
