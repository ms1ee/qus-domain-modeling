"""Three-stage order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

from typing import Any, Dict, Tuple

from ..core.project_models import (
    BUSINESS_CIRCLE_FACTORS,
    DEFAULT_LOCATION_FACTOR,
    Project,
)
from .time_series import build_period_curves

BASE_IN_STORE_RATE = 0.6


def unit_price_after_subsidy(project: Project) -> float:
    """Customer unit price after the platform subsidy discount."""
    rate = min(max(project.platform_subsidy_rate, 0.0), 1.0)
    return project.avg_item_price * (1.0 - rate)


def location_factor(business_circle_type: str) -> Tuple[float, bool]:
    """Return (exposure factor, whether a known business district type matched)."""
    text = (business_circle_type or "").strip().lower()
    for key, factor in BUSINESS_CIRCLE_FACTORS.items():
        if key in text:
            return factor, True
    return DEFAULT_LOCATION_FACTOR, False


def category_match_score(categories: Dict[str, float]) -> float:
    """Category match in [0.5, 1.0] based on how evenly the category mix is spread."""
    positive = [v for v in categories.values() if v > 0]
    count = len(positive)
    if count <= 1:
        return 0.5
    total = sum(positive)
    shares = [v / total for v in positive]
    hhi = sum(s * s for s in shares)
    diversity = 1.0 - hhi
    max_diversity = 1.0 - 1.0 / count
    normalised = diversity / max_diversity if max_diversity > 0 else 0.0
    return 0.5 + 0.5 * min(max(normalised, 0.0), 1.0)


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Predict average daily orders and the period volume fluctuation curves."""
    factor, matched = location_factor(project.business_circle_type)
    exposed = max(project.daily_customers, 0.0) * factor

    match_score = category_match_score(project.categories)
    category_influence = max(project.category_influence_factor, 0.0)
    in_store_rate = min(1.0, BASE_IN_STORE_RATE * min(match_score * category_influence, 1.0))

    subsidy = min(max(project.platform_subsidy_rate, 0.0), 1.0)
    price_factor = 1.0 + project.price_elasticity_coefficient * subsidy
    order_rate = min(1.0, max(project.conversion_rate, 0.0) * price_factor)

    predicted = exposed * in_store_rate * order_rate
    curves = build_period_curves(predicted)

    return {
        "exposed_customers": round(exposed, 2),
        "location_factor": factor,
        "location_type_matched": matched,
        "category_match_score": round(match_score, 4),
        "category_influence_factor": category_influence,
        "in_store_conversion_rate": round(in_store_rate, 4),
        "base_conversion_rate": project.conversion_rate,
        "order_conversion_rate": round(order_rate, 4),
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": project.price_elasticity_coefficient,
        "price_factor": round(price_factor, 4),
        "subsidy_adjusted_unit_price": round(unit_price_after_subsidy(project), 4),
        "predicted_daily_orders": round(predicted, 4),
        "time_period_curves": curves,
    }
