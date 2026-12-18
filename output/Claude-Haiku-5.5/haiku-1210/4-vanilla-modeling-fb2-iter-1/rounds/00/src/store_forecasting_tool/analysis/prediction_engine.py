"""Three-stage order volume forecasting engine."""

from __future__ import annotations

from typing import Dict

from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
)
from .time_series import build_fluctuation_curves

# Location keywords -> exposure factor (first match wins; order matters).
LOCATION_EXPOSURE_FACTORS = (
    ("core commercial", 1.30),
    ("business district", 1.25),
    ("transport hub", 1.25),
    ("subway", 1.20),
    ("commercial", 1.20),
    ("tourist", 1.15),
    ("university", 1.10),
    ("residential", 0.95),
    ("community", 0.90),
    ("industrial", 0.80),
)
DEFAULT_EXPOSURE_FACTOR = 1.0
IN_STORE_BASE_RATE = 0.60
CATEGORY_MATCH_FLOOR = 0.60
CATEGORY_MATCH_SLOPE = 0.60


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_exposure_factor(business_circle_type: str) -> float:
    text = str(business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_EXPOSURE_FACTORS:
        if keyword in text:
            return factor
    return DEFAULT_EXPOSURE_FACTOR


def category_diversity_index(categories: Dict[str, float]) -> float:
    """Simpson-style diversity index (1 - sum of squared shares)."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(values)
    if total <= 0:
        return 0.0
    return 1.0 - sum((v / total) ** 2 for v in values)


def predict_daily_orders(project) -> Dict:
    """Predict average daily orders through exposure -> in-store -> order conversion.

    Subsidy effect: customer unit price = list price * (1 - subsidy rate); the demand
    uplift follows a price elasticity model: uplift = elasticity * subsidy rate.
    """
    subsidy = _clamp(float(getattr(project, "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)), 0.0, 1.0)
    elasticity = max(0.0, float(getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY)))
    influence = max(0.0, float(getattr(project, "category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)))

    # Stage 1: exposure prediction based on location factors.
    exposure_factor = location_exposure_factor(project.business_circle_type)
    exposed = max(0.0, float(project.daily_customers)) * exposure_factor

    # Stage 2: in-store conversion based on category match.
    diversity = category_diversity_index(project.categories)
    category_match = CATEGORY_MATCH_FLOOR + CATEGORY_MATCH_SLOPE * diversity
    in_store_rate = _clamp(IN_STORE_BASE_RATE * category_match * influence, 0.0, 1.0)

    # Stage 3: order conversion based on price sensitivity.
    subsidy_uplift = elasticity * subsidy
    order_rate = _clamp(float(project.conversion_rate) * (1.0 + subsidy_uplift), 0.0, 1.0)

    list_price = float(project.avg_item_price)
    customer_price = list_price * (1.0 - subsidy)
    daily_orders = exposed * in_store_rate * order_rate

    conversion_chain = [
        {
            "stageName": "Exposure prediction",
            "conversionRate": round(exposure_factor, 4),
            "basis": f"Location factor for business circle '{project.business_circle_type}'",
            "value": round(exposed, 2),
        },
        {
            "stageName": "In-store conversion",
            "conversionRate": round(in_store_rate, 4),
            "basis": f"Category match index {category_match:.3f} (diversity {diversity:.3f}) x influence {influence:.2f}",
            "value": round(exposed * in_store_rate, 2),
        },
        {
            "stageName": "Order conversion",
            "conversionRate": round(order_rate, 4),
            "basis": f"Price sensitivity: elasticity {elasticity:.2f} x subsidy {subsidy:.1%}",
            "value": round(daily_orders, 2),
        },
    ]

    return {
        "exposed_customers": exposed,
        "location_exposure_factor": exposure_factor,
        "category_diversity_index": diversity,
        "category_match_index": category_match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "category_influence_factor": influence,
        "subsidy_demand_uplift": subsidy_uplift,
        "base_list_price": list_price,
        "customer_unit_price": customer_price,
        "conversion_chain": conversion_chain,
        "predicted_daily_orders": daily_orders,
        "fluctuation_curves": build_fluctuation_curves(daily_orders),
    }
