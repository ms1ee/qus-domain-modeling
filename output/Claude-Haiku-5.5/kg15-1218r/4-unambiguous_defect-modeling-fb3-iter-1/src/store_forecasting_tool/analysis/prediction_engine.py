"""Order volume forecasting engine.

Three-step conversion chain:
  1. exposure rate (location factor)            -> exposed customers
  2. in-store conversion rate (category match)  -> in-store customers
  3. order conversion rate (price sensitivity)  -> orders

A platform subsidy lowers the customer unit price; the constant elasticity
model (1 - s) ** (-e) gives the volume multiplier. A category influence factor
scales the final volume.
"""

from __future__ import annotations

import math
from typing import Dict

from ..core.project_models import Project
from .demand_curve import build_fluctuation_curves

LOCATION_EXPOSURE_RATES: Dict[str, float] = {
    "transport hub": 0.75,
    "mall": 0.70,
    "office": 0.65,
    "commercial street": 0.60,
    "tourist": 0.60,
    "campus": 0.55,
    "residential": 0.50,
    "community": 0.45,
}
DEFAULT_EXPOSURE_RATE = 0.50
CATEGORY_MATCH_BASE = 0.90
CATEGORY_MATCH_SPAN = 0.20
BASE_ORDER_CONVERSION_RATE = 0.40
MAX_SUBSIDY_RATE = 0.90


def estimate_exposure_rate(business_circle_type: str) -> float:
    """Exposure rate of passing customers based on the business district type."""
    key = str(business_circle_type).strip().lower()
    for name, rate in LOCATION_EXPOSURE_RATES.items():
        if name in key:
            return rate
    return DEFAULT_EXPOSURE_RATE


def calculate_category_match(categories: Dict[str, float]) -> float:
    """Category match multiplier in [0.9, 1.1] based on category diversity.

    Diversity is the normalized Shannon entropy of the category ratios.
    """
    positive = [ratio for ratio in categories.values() if ratio > 0]
    total = sum(positive)
    if len(positive) <= 1 or total <= 0:
        return CATEGORY_MATCH_BASE
    probabilities = [ratio / total for ratio in positive]
    entropy = -sum(p * math.log(p) for p in probabilities)
    diversity = entropy / math.log(len(probabilities))
    return CATEGORY_MATCH_BASE + CATEGORY_MATCH_SPAN * diversity


def calculate_price_response(list_price: float, subsidy_rate: float, elasticity: float):
    """Return (customer unit price after subsidy, volume multiplier)."""
    subsidy = min(max(float(subsidy_rate), 0.0), MAX_SUBSIDY_RATE)
    elasticity = max(float(elasticity), 0.0)
    effective_price = float(list_price) * (1.0 - subsidy)
    volume_multiplier = (1.0 - subsidy) ** (-elasticity) if subsidy > 0 else 1.0
    return effective_price, volume_multiplier


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and related chain values for a project."""
    exposure_rate = estimate_exposure_rate(project.business_circle_type)
    exposed_customers = project.daily_customers * exposure_rate

    category_match = calculate_category_match(project.categories)
    in_store_rate = min(max(project.conversion_rate * category_match, 0.0), 1.0)
    in_store_customers = exposed_customers * in_store_rate

    effective_price, volume_multiplier = calculate_price_response(
        project.avg_item_price, project.subsidy_rate, project.price_elasticity
    )
    order_conversion_rate = min(BASE_ORDER_CONVERSION_RATE * volume_multiplier, 1.0)

    influence = max(float(project.category_influence_factor), 0.0)
    predicted = in_store_customers * order_conversion_rate * influence

    return {
        "exposure_rate": exposure_rate,
        "exposed_customers": exposed_customers,
        "category_match": category_match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_customers": in_store_customers,
        "order_conversion_rate": order_conversion_rate,
        "subsidy_rate": float(project.subsidy_rate),
        "price_elasticity": float(project.price_elasticity),
        "subsidy_volume_multiplier": volume_multiplier,
        "category_influence_factor": influence,
        "list_price": float(project.avg_item_price),
        "avg_item_price": effective_price,
        "predicted_daily_orders": predicted,
        "fluctuation_curves": build_fluctuation_curves(predicted),
    }
