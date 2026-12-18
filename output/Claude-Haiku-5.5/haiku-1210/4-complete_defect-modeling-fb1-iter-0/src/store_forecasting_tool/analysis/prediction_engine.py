"""Three-stage order volume forecasting engine."""
from __future__ import annotations

from typing import Any, Dict

from ..core.project_models import Project
from .time_series import build_demand_profile

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
BASE_ORDER_CONVERSION_RATE = 0.6
MAX_ORDER_CONVERSION_RATE = 0.95
IDEAL_CATEGORY_DIVERSITY = 0.65

LOCATION_FACTORS = {
    "transport": 1.20,
    "business district": 1.15,
    "commercial": 1.10,
    "tourist": 1.10,
    "university": 1.05,
    "community": 0.95,
    "residential": 0.90,
}


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = business_circle_type.strip().lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in key:
            return factor
    return 1.0


def category_match_factor(categories: Dict[str, float]) -> float:
    """In-store conversion multiplier based on category diversity (1 - HHI)."""
    total = sum(categories.values())
    if total <= 0:
        return 0.8
    shares = [value / total for value in categories.values()]
    diversity = 1.0 - sum(share * share for share in shares)
    return min(1.2, max(0.8, diversity / IDEAL_CATEGORY_DIVERSITY))


def predict_with_parameters(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR,
) -> Dict[str, Any]:
    """Forecast average daily orders with explicit adjustable parameters."""
    if not 0.0 <= subsidy_rate < 1.0:
        raise ValueError("subsidy_rate must be in [0, 1)")
    if price_elasticity < 0:
        raise ValueError("price_elasticity must be non-negative")
    if category_influence_factor <= 0:
        raise ValueError("category_influence_factor must be positive")

    # Stage 1: exposure prediction based on location factors.
    loc_factor = location_factor(project.business_circle_type)
    exposure = project.daily_customers * loc_factor

    # Stage 2: in-store conversion based on category match.
    match = category_match_factor(project.categories)
    in_store_rate = min(1.0, project.conversion_rate * match)

    # Stage 3: order conversion based on price sensitivity to subsidies.
    demand_uplift = 1.0 + price_elasticity * subsidy_rate
    order_rate = min(MAX_ORDER_CONVERSION_RATE, BASE_ORDER_CONVERSION_RATE * demand_uplift)

    predicted = exposure * in_store_rate * order_rate * category_influence_factor
    multipliers, curves = build_demand_profile(predicted)

    stages = [
        {
            "stageName": "exposure",
            "conversionRate": loc_factor,
            "basis": f"location factor for business district type '{project.business_circle_type}'",
            "value": round(exposure, 4),
        },
        {
            "stageName": "in_store_conversion",
            "conversionRate": in_store_rate,
            "basis": f"base conversion {project.conversion_rate:.2%} x category match {match:.2f}",
            "value": round(exposure * in_store_rate, 4),
        },
        {
            "stageName": "order_conversion",
            "conversionRate": order_rate,
            "basis": f"price sensitivity: subsidy {subsidy_rate:.2%}, elasticity {price_elasticity:.2f}",
            "value": round(predicted, 4),
        },
    ]

    return {
        "predicted_daily_orders": round(predicted, 4),
        "exposure": round(exposure, 4),
        "in_store_conversion_rate": round(in_store_rate, 6),
        "order_conversion_rate": round(order_rate, 6),
        "category_match": round(match, 4),
        "subsidy_rate": subsidy_rate,
        "price_elasticity": price_elasticity,
        "category_influence_factor": category_influence_factor,
        "conversion_stages": stages,
        "day_type_multipliers": {k: round(v, 4) for k, v in multipliers.items()},
        "demand_curves": curves,
    }


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast daily orders using default subsidy, elasticity and category factor."""
    return predict_with_parameters(project)
