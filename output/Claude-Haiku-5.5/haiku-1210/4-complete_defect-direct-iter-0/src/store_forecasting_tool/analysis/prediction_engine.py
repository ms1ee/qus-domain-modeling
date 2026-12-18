"""Three-tier order volume forecasting engine.

Chain: exposure (location factors) -> in-store conversion (category match)
-> order conversion (price sensitivity, platform subsidy, elasticity).
"""
from __future__ import annotations

import re
from typing import Dict, Tuple

from ..core.project_models import Project
from .scenario import ScenarioSettings, get_scenario
from .time_series import build_fluctuation_curves

BASE_EXPOSURE_RATE = 0.6          # share of potential customers exposed at location factor 1.0
BASE_IN_STORE_RATE = 0.45         # share of exposed customers entering at category match 1.0
BENCHMARK_PRICE = 35.0            # reference average item price (CNY)
MISSING_LOCATION_PENALTY = 0.95   # applied when coordinates are not provided

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "business_district": 1.15,
    "transport_hub": 1.25,
    "office": 1.10,
    "tourist": 1.10,
    "campus": 1.05,
    "mixed": 1.00,
    "residential": 0.95,
}

CATEGORY_APPEAL: Dict[str, float] = {
    "main_meal": 1.00,
    "meal": 1.00,
    "combo": 1.08,
    "set_meal": 1.08,
    "beverage": 1.05,
    "drink": 1.05,
    "snack": 0.95,
    "side_dish": 0.97,
    "dessert": 0.98,
}
DEFAULT_CATEGORY_APPEAL = 1.0


def _normalize_key(text: str) -> str:
    return re.sub(r"[\s\-]+", "_", str(text).strip().lower())


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(project: Project) -> float:
    """Location exposure factor from business district type and coordinates."""
    circle = LOCATION_EXPOSURE_FACTORS.get(_normalize_key(project.business_circle_type), 1.0)
    has_coordinates = not (project.longitude == 0 and project.latitude == 0)
    coordinate_factor = 1.0 if has_coordinates else MISSING_LOCATION_PENALTY
    return circle * coordinate_factor


def exposure_rate(project: Project) -> float:
    """Tier 1: share of potential customers exposed to the store."""
    return _clamp(BASE_EXPOSURE_RATE * location_factor(project), 0.0, 1.0)


def category_match_index(categories: Dict[str, float]) -> float:
    """Ratio-weighted appeal of the category composition (about 1.0 when neutral)."""
    total = sum(max(0.0, ratio) for ratio in categories.values())
    if total <= 0:
        return 1.0
    weighted = 0.0
    for name, ratio in categories.items():
        appeal = CATEGORY_APPEAL.get(_normalize_key(name), DEFAULT_CATEGORY_APPEAL)
        weighted += max(0.0, ratio) * appeal
    return weighted / total


def in_store_conversion_rate(project: Project) -> float:
    """Tier 2: share of exposed customers who enter, based on category match."""
    return _clamp(BASE_IN_STORE_RATE * category_match_index(project.categories), 0.0, 1.0)


def order_conversion(project: Project, scenario: ScenarioSettings) -> Tuple[float, float, float]:
    """Tier 3: share of store visitors who place an order.

    Returns (order_conversion_rate, subsidy_uplift, price_factor).
    Platform subsidy lowers the customer unit price by ``subsidy_rate``; with
    price elasticity e the demand uplift is 1 + e * subsidy_rate.
    """
    elasticity = scenario.price_elasticity
    subsidy_uplift = 1.0 + elasticity * scenario.subsidy_rate
    price_exponent = max(elasticity - 1.0, 0.0)
    if project.avg_item_price > 0:
        price_factor = (BENCHMARK_PRICE / project.avg_item_price) ** price_exponent
    else:
        price_factor = 1.0
    price_factor = _clamp(price_factor, 0.5, 1.5)
    rate = _clamp(project.conversion_rate * subsidy_uplift * price_factor, 0.0, 1.0)
    return rate, subsidy_uplift, price_factor


def predict_daily_orders(project) -> dict:
    """Forecast average daily orders and fluctuation curves for a project."""
    scenario = get_scenario()
    scenario.validate()

    exp_rate = exposure_rate(project)
    exposed_customers = project.daily_customers * exp_rate

    in_store_rate = in_store_conversion_rate(project)
    in_store_customers = exposed_customers * in_store_rate

    order_rate, subsidy_uplift, price_factor = order_conversion(project, scenario)
    base_orders = in_store_customers * order_rate

    category_factor = scenario.category_influence_factor
    predicted = base_orders * category_factor

    customer_unit_price = project.avg_item_price * (1.0 - scenario.subsidy_rate)
    curves = build_fluctuation_curves(predicted)

    return {
        "location_factor": location_factor(project),
        "exposure_rate": exp_rate,
        "exposed_customers": exposed_customers,
        "category_match_index": category_match_index(project.categories),
        "in_store_conversion_rate": in_store_rate,
        "in_store_customers": in_store_customers,
        "order_conversion_rate": order_rate,
        "price_factor": price_factor,
        "subsidy_rate": scenario.subsidy_rate,
        "price_elasticity": scenario.price_elasticity,
        "subsidy_order_uplift": subsidy_uplift,
        "customer_unit_price": customer_unit_price,
        "category_influence_factor": category_factor,
        "predicted_daily_orders": predicted,
        "weekday_orders": curves["weekday_orders"],
        "weekend_orders": curves["weekend_orders"],
        "holiday_orders": curves["holiday_orders"],
        "daily_fluctuation_curve": curves["day_curve"],
    }
