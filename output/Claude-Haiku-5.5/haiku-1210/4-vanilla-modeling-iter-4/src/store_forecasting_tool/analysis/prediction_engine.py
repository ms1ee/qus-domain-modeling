"""Order volume forecasting engine.

Three-tier conversion chain:
    1. exposure prediction (daily traffic x location factor)
    2. in-store conversion rate (based on category match with the ideal mix)
    3. order conversion rate (base conversion adjusted by price sensitivity
       to the platform subsidy, using the price elasticity coefficient)

The result is multiplied by the category influence factor.
"""

from __future__ import annotations

from typing import Dict

from .stl import build_weekly_fluctuation, DECOMPOSITION_METHOD


BASE_IN_STORE_RATE = 0.35
DEFAULT_LOCATION_FACTOR = 1.0
LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "transport": 1.30,
    "tourist": 1.25,
    "commercial": 1.20,
    "business": 1.20,
    "university": 1.15,
    "office": 1.10,
    "mixed": 1.00,
    "residential": 0.90,
}
IDEAL_CATEGORY_MIX: Dict[str, float] = {
    "main": 0.45,
    "side": 0.20,
    "drink": 0.20,
    "dessert": 0.15,
}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(business_circle_type).strip().lower()
    for keyword, factor in LOCATION_EXPOSURE_FACTORS.items():
        if keyword in key:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match_score(categories: Dict[str, float]) -> float:
    """Score in [0, 1] describing how closely the category mix matches the ideal mix.

    Returns a neutral 0.5 when the store's categories share no names with the
    ideal taxonomy or when no categories are provided.
    """
    if not categories:
        return 0.5
    normalized = {str(k).strip().lower(): float(v) for k, v in categories.items()}
    if not any(key in normalized for key in IDEAL_CATEGORY_MIX):
        return 0.5
    deviation = sum(
        abs(normalized.get(key, 0.0) - ideal) for key, ideal in IDEAL_CATEGORY_MIX.items()
    )
    return _clamp(1.0 - deviation / 2.0, 0.0, 1.0)


def predict_daily_orders(project) -> dict:
    """Forecast average daily orders and fluctuation curves for a project."""
    subsidy = _clamp(float(getattr(project, "platform_subsidy_rate", 0.05)), 0.0, 1.0)
    elasticity = max(0.0, float(getattr(project, "price_elasticity", 1.5)))
    influence = max(0.0, float(getattr(project, "category_influence", 1.0)))

    # Stage 1: exposure prediction
    location_factor = location_exposure_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * location_factor

    # Stage 2: in-store conversion based on category match
    match = category_match_score(project.categories)
    in_store_rate = BASE_IN_STORE_RATE * (0.7 + 0.6 * match)

    # Stage 3: order conversion adjusted by price sensitivity to the subsidy
    price_lift = elasticity * subsidy
    order_rate = _clamp(float(project.conversion_rate) * (1.0 + price_lift), 0.0, 1.0)

    effective_price = float(project.avg_item_price) * (1.0 - subsidy)
    predicted = exposure * in_store_rate * order_rate * influence

    fluctuation = build_weekly_fluctuation(predicted)
    fluctuation_curves = {
        "weekday": {"values": fluctuation["weekday"], "decomposition_method": DECOMPOSITION_METHOD},
        "weekend": {"values": fluctuation["weekend"], "decomposition_method": DECOMPOSITION_METHOD},
        "holiday": {"values": fluctuation["holiday"], "decomposition_method": DECOMPOSITION_METHOD},
    }

    stages = [
        {
            "stage_name": "exposurePrediction",
            "rate": location_factor,
            "basis": f"Location factor for business district '{project.business_circle_type}'",
            "value": exposure,
        },
        {
            "stage_name": "inStoreConversion",
            "rate": in_store_rate,
            "basis": f"Category match score {match:.2f} against ideal mix",
            "value": exposure * in_store_rate,
        },
        {
            "stage_name": "orderConversion",
            "rate": order_rate,
            "basis": f"Subsidy {subsidy:.1%} x elasticity {elasticity:.2f} price lift",
            "value": predicted,
        },
    ]

    return {
        "predicted_daily_orders": predicted,
        "exposure": exposure,
        "location_factor": location_factor,
        "category_match": match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "category_influence": influence,
        "effective_customer_price": effective_price,
        "conversion_stages": stages,
        "fluctuation_curves": fluctuation_curves,
        "daily_profile": fluctuation["daily_profile"],
    }
