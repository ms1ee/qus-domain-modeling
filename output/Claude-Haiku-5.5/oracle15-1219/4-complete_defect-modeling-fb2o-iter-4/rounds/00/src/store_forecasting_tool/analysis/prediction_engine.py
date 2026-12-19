"""Order volume forecasting engine.

Three-stage conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity with platform subsidy).
"""

from __future__ import annotations

from typing import Dict, List

from ..core.project_models import Project
from .stl import stl_decompose

BASE_ORDER_CONVERSION = 0.85
LOCATION_EXPOSURE_FACTORS = {
    "transport hub": 1.30,
    "commercial": 1.20,
    "office": 1.15,
    "tourist": 1.10,
    "school": 1.05,
    "mixed": 1.00,
    "residential": 0.90,
}
# Monday .. Sunday relative order intensity used to synthesise history
WEEKDAY_PATTERN = (1.00, 1.00, 1.00, 1.02, 1.10, 1.35, 1.25)
HOLIDAY_MULTIPLIER = 1.40
HOLIDAY_DAYS = 3
HISTORY_WEEKS = 8
HISTORY_LEVEL = 1000.0


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = (business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_EXPOSURE_FACTORS.items():
        if keyword in key:
            return factor
    return 1.0


def category_match_factor(categories: Dict[str, float]) -> float:
    """In-store conversion multiplier: a more diversified menu matches more tastes.

    Ranges from 0.8 (single category) upwards as the largest share shrinks.
    """
    values = [max(0.0, float(v)) for v in categories.values()]
    total = sum(values)
    if total <= 0:
        return 1.0
    top_share = max(values) / total
    return 0.8 + 0.4 * (1.0 - top_share)


def predict_fluctuation_curves(average_daily_orders: float) -> Dict[str, object]:
    """Build weekday / weekend / holiday order curves using STL decomposition.

    No historical sales are supplied, so a representative multi-week history is
    synthesised from WEEKDAY_PATTERN, decomposed with STL, and the recovered
    seasonal profile is rescaled so that its weekly mean equals the forecast.
    """
    history: List[float] = []
    for _ in range(HISTORY_WEEKS):
        history.extend(HISTORY_LEVEL * p for p in WEEKDAY_PATTERN)
    decomposition = stl_decompose(history, period=7)
    trend_values = decomposition["trend"]
    trend_level = sum(trend_values) / len(trend_values)
    pattern = decomposition["seasonal_pattern"]
    scale = average_daily_orders / trend_level if trend_level else 0.0

    daily_profile = [average_daily_orders + s * scale for s in pattern]
    weekday = daily_profile[:5]
    weekend = daily_profile[5:]
    holiday = [average_daily_orders * HOLIDAY_MULTIPLIER] * HOLIDAY_DAYS
    return {
        "weekday": [round(v, 4) for v in weekday],
        "weekend": [round(v, 4) for v in weekend],
        "holiday": [round(v, 4) for v in holiday],
        "daily_profile": [round(v, 4) for v in daily_profile],
    }


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and the related conversion chain."""
    model = project.forecast_model
    subsidy = _clamp(float(model.platform_subsidy_rate), 0.0, 0.9)
    elasticity = max(0.0, float(model.price_elasticity_coefficient))
    category_factor = max(0.0, float(model.category_influence_factor))

    loc_factor = location_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * loc_factor

    match_factor = category_match_factor(project.categories)
    in_store_rate = _clamp(float(project.conversion_rate) * match_factor, 0.0, 1.0)

    # A subsidy lowers the customer price by `subsidy`; price elasticity turns
    # that price drop into a relative uplift of the order conversion rate.
    order_rate = _clamp(BASE_ORDER_CONVERSION * (1.0 + elasticity * subsidy), 0.0, 1.0)

    average_orders = exposure * in_store_rate * order_rate * category_factor
    effective_price = float(project.avg_item_price) * (1.0 - subsidy)
    curves = predict_fluctuation_curves(average_orders)

    return {
        "exposure": round(exposure, 4),
        "location_factor": loc_factor,
        "category_match_factor": round(match_factor, 4),
        "in_store_conversion_rate": round(in_store_rate, 6),
        "order_conversion_rate": round(order_rate, 6),
        "category_influence_factor": category_factor,
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "effective_item_price": round(effective_price, 4),
        "average_daily_orders": round(average_orders, 4),
        "predicted_daily_orders": round(average_orders, 4),
        "fluctuation_curves": curves,
    }
