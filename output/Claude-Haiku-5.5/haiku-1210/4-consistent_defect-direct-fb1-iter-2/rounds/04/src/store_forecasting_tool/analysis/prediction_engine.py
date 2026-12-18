"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

from typing import Any, Dict, Mapping

from ..core.project_models import Project
from .time_series import build_fluctuation_curves

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
BASE_IN_STORE_RATE = 0.50
DEFAULT_LOCATION_FACTOR = 1.0

LOCATION_FACTORS: Dict[str, float] = {
    "cbd": 1.20,
    "office park": 1.10,
    "university": 1.15,
    "tourist": 1.20,
    "transport hub": 1.25,
    "residential": 1.00,
    "community": 0.90,
}


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on business district type."""
    return LOCATION_FACTORS.get(str(business_circle_type).strip().lower(), DEFAULT_LOCATION_FACTOR)


def category_match_score(
    categories: Mapping[str, float],
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> float:
    """Category match factor for in-store conversion; higher with a more diverse mix."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    if not values:
        return 0.9 * category_influence
    total = sum(values)
    shares = [v / total for v in values]
    n = len(shares)
    diversity = 1.0 - sum(s * s for s in shares)
    max_diversity = 1.0 - 1.0 / n
    normalized = diversity / max_diversity if max_diversity > 0 else 0.0
    return (0.9 + 0.2 * normalized) * category_influence


def predict_with_parameters(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> Dict[str, Any]:
    """Run the two-tier conversion model with adjustable operational parameters."""
    if not 0.0 <= subsidy_rate < 1.0:
        raise ValueError("subsidy_rate must be in [0, 1)")
    if price_elasticity < 0.0:
        raise ValueError("price_elasticity must be non-negative")
    if not 0.0 < category_influence <= 2.0:
        raise ValueError("category_influence must be in (0, 2]")

    original_price = float(project.avg_item_price)
    factor = location_factor(project.business_circle_type)
    exposure = max(float(project.daily_customers), 0.0) * factor

    match = category_match_score(project.categories, category_influence)
    in_store_rate = min(BASE_IN_STORE_RATE * match, 1.0)
    in_store_visitors = exposure * in_store_rate

    demand_uplift = 1.0 + price_elasticity * subsidy_rate
    base_conversion = float(project.conversion_rate)
    order_conversion = min(base_conversion * demand_uplift, 1.0)
    effective_price = original_price * (1.0 - subsidy_rate)

    predicted_orders = in_store_visitors * order_conversion
    curves = build_fluctuation_curves(predicted_orders)

    return {
        "exposure_customers": round(exposure, 2),
        "location_factor": factor,
        "category_match_score": round(match, 4),
        "in_store_rate": round(in_store_rate, 4),
        "in_store_visitors": round(in_store_visitors, 2),
        "base_order_conversion_rate": round(base_conversion, 4),
        "order_conversion_rate": round(order_conversion, 4),
        "subsidy_rate": subsidy_rate,
        "price_elasticity": price_elasticity,
        "category_influence": category_influence,
        "original_unit_price": round(original_price, 2),
        "effective_unit_price": round(effective_price, 4),
        "predicted_daily_orders": round(predicted_orders, 4),
        "fluctuation_curves": curves,
    }


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast daily orders with default subsidy, elasticity and category influence."""
    return predict_with_parameters(project)
