"""Order volume forecasting engine.

Conversion chain:
    exposure prediction (location factor)
    -> in-store conversion (category match)
    -> order conversion (price sensitivity under platform subsidy)
"""

from __future__ import annotations

import math
from typing import Any, Dict

from ..core.project_models import Project
from .time_series import DECOMPOSITION_METHOD, build_volume_curves

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
BASE_IN_STORE_CONVERSION = 0.35
MIN_CATEGORY_MATCH = 0.8
MAX_CATEGORY_MATCH = 1.2
DEFAULT_LOCATION_FACTOR = 1.0

LOCATION_EXPOSURE_FACTORS = {
    "transit": 1.30,
    "station": 1.30,
    "subway": 1.30,
    "tourist": 1.25,
    "scenic": 1.25,
    "commercial": 1.20,
    "shopping": 1.20,
    "mall": 1.20,
    "office": 1.15,
    "university": 1.10,
    "campus": 1.10,
    "residential": 1.00,
}


def get_exposure_factor(business_circle_type: str) -> float:
    """Location exposure factor derived from the business district type."""
    text = (business_circle_type or "").lower()
    for keyword, factor in LOCATION_EXPOSURE_FACTORS.items():
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def compute_category_match(categories: Dict[str, float]) -> float:
    """Category match factor in [0.8, 1.2] based on menu diversity (normalised entropy)."""
    values = [value for value in categories.values() if value > 0]
    total = sum(values)
    if len(values) <= 1 or total <= 0:
        return MIN_CATEGORY_MATCH
    probabilities = [value / total for value in values]
    entropy = -sum(p * math.log(p) for p in probabilities)
    normalized = entropy / math.log(len(probabilities))
    return MIN_CATEGORY_MATCH + (MAX_CATEGORY_MATCH - MIN_CATEGORY_MATCH) * normalized


def predict_daily_orders(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> Dict[str, Any]:
    """Predict average daily orders and related forecast details.

    ``subsidy_rate`` reduces the customer unit price; the demand response follows
    ``1 + price_elasticity * subsidy_rate``. ``category_influence`` scales the
    overall order volume to simulate category structure changes.
    """
    if not 0.0 <= subsidy_rate < 1.0:
        raise ValueError("subsidy_rate must be in [0, 1)")
    if price_elasticity < 0:
        raise ValueError("price_elasticity must be non-negative")
    if category_influence < 0:
        raise ValueError("category_influence must be non-negative")

    exposure_factor = get_exposure_factor(project.business_circle_type)
    exposure = project.daily_customers * exposure_factor

    category_match = compute_category_match(project.categories)
    in_store_conversion = min(1.0, BASE_IN_STORE_CONVERSION * category_match)

    effective_unit_price = project.avg_item_price * (1.0 - subsidy_rate)
    price_multiplier = 1.0 + price_elasticity * subsidy_rate
    order_conversion = min(1.0, project.conversion_rate * price_multiplier)

    visitors = exposure * in_store_conversion
    predicted_orders = visitors * order_conversion * category_influence

    return {
        "exposure_prediction": exposure,
        "exposure_factor": exposure_factor,
        "category_match_factor": category_match,
        "in_store_conversion_rate": in_store_conversion,
        "base_order_conversion_rate": project.conversion_rate,
        "order_conversion_rate": order_conversion,
        "subsidy_rate": subsidy_rate,
        "price_elasticity_coefficient": price_elasticity,
        "effective_unit_price": effective_unit_price,
        "category_influence_factor": category_influence,
        "predicted_daily_orders": predicted_orders,
        "volume_curve_method": DECOMPOSITION_METHOD,
        "volume_curves": build_volume_curves(predicted_orders),
    }
