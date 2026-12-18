"""Three-tier order volume forecasting engine.

exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).
"""

from __future__ import annotations

from typing import Dict

from ..core.project_models import Project
from .time_series import fluctuation_curves

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
BASE_ORDER_CONVERSION = 0.85

# Substring of business circle type -> exposure multiplier.
BUSINESS_CIRCLE_FACTORS: Dict[str, float] = {
    "transport hub": 1.30,
    "commercial": 1.25,
    "downtown": 1.25,
    "business district": 1.20,
    "tourist": 1.20,
    "office": 1.15,
    "university": 1.10,
    "residential": 1.00,
    "community": 0.95,
    "suburban": 0.85,
}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(business_circle_type).strip().lower()
    for label, factor in BUSINESS_CIRCLE_FACTORS.items():
        if label in key:
            return factor
    return 1.0


def category_match_factor(categories: Dict[str, float]) -> float:
    """In-store conversion multiplier from category diversity (0.85 - 1.15).

    A balanced three-level category mix matches a wider range of customer
    preferences and therefore converts better than a single dominant category.
    """
    if not categories:
        return 1.0
    positive = [v for v in categories.values() if v > 0]
    total = sum(positive)
    if total <= 0:
        return 1.0
    shares = [v / total for v in positive]
    n = len(shares)
    if n == 1:
        diversity = 0.0
    else:
        hhi = sum(s * s for s in shares)
        diversity = _clamp((1.0 - hhi) / (1.0 - 1.0 / n), 0.0, 1.0)
    return 0.85 + 0.30 * diversity


def predict_daily_orders(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> dict:
    """Forecast the average daily order volume and related intermediate values."""
    if not 0.0 <= subsidy_rate <= 0.5:
        raise ValueError("subsidy_rate must be within [0, 0.5]")
    if price_elasticity < 0:
        raise ValueError("price_elasticity must be non-negative")
    if category_influence < 0:
        raise ValueError("category_influence must be non-negative")

    # Tier 1: exposure from location factors
    loc = location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * loc

    # Tier 2: in-store conversion from category match
    category_match = category_match_factor(project.categories)
    in_store_rate = _clamp(float(project.conversion_rate) * category_match, 0.0, 1.0)
    in_store_visitors = exposure * in_store_rate

    # Tier 3: order conversion from price sensitivity.
    # The platform subsidy lowers the customer unit price by subsidy_rate;
    # demand changes by elasticity * (-price change).
    price_change = -subsidy_rate
    demand_change = -price_elasticity * price_change
    order_rate = _clamp(BASE_ORDER_CONVERSION * (1.0 + demand_change), 0.0, 1.0)

    predicted = in_store_visitors * order_rate * category_influence
    subsidized_price = float(project.avg_item_price) * (1.0 + price_change)
    fluctuation = fluctuation_curves(predicted)

    return {
        "location_factor": loc,
        "exposure": exposure,
        "category_match_factor": category_match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": price_elasticity,
        "category_influence": category_influence,
        "subsidized_unit_price": subsidized_price,
        "predicted_daily_orders": predicted,
        "fluctuation": fluctuation,
    }
