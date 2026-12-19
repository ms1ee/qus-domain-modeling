"""Order volume forecasting engine.

Conversion chain:
    exposure (location factor x passing customers)
    -> in-store conversion (category match)
    -> order conversion (price sensitivity via platform subsidy and elasticity)
    -> category influence factor
"""

from __future__ import annotations

from ..core.project_models import Project
from .time_series import build_fluctuation_curves

LOCATION_EXPOSURE_FACTORS: dict[str, float] = {
    "cbd": 1.20,
    "transport hub": 1.25,
    "commercial street": 1.15,
    "office park": 1.10,
    "university": 1.05,
    "residential": 0.95,
    "other": 1.00,
}
CATEGORY_APPEAL: dict[str, float] = {
    "main": 0.55,
    "side": 0.40,
    "beverage": 0.35,
}
DEFAULT_CATEGORY_APPEAL = 0.45
REFERENCE_CATEGORY_MATCH = 0.45
BASE_IN_STORE_CONVERSION = 0.30
IN_STORE_MATCH_BOUNDS = (0.7, 1.3)


def location_exposure_factor(business_circle_type: str) -> float:
    """Return the exposure multiplier for a business district type."""
    key = business_circle_type.strip().lower()
    return LOCATION_EXPOSURE_FACTORS.get(key, LOCATION_EXPOSURE_FACTORS["other"])


def category_match_score(categories: dict) -> float:
    """Weighted category appeal score in [0, 1] from the category composition."""
    total = sum(float(r) for r in categories.values())
    if total <= 0:
        return 0.0
    score = sum(
        float(ratio) * CATEGORY_APPEAL.get(str(name).strip().lower(), DEFAULT_CATEGORY_APPEAL)
        for name, ratio in categories.items()
    )
    return score / total


def in_store_conversion_rate(match_score: float) -> float:
    """In-store conversion scaled by category match relative to the reference."""
    low, high = IN_STORE_MATCH_BOUNDS
    scale = min(max(match_score / REFERENCE_CATEGORY_MATCH, low), high)
    return BASE_IN_STORE_CONVERSION * scale


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and customer unit price for a project."""
    subsidy_rate = project.get_setting("subsidy_rate")
    elasticity = project.get_setting("price_elasticity")
    category_factor = project.get_setting("category_factor")
    holiday_uplift = project.get_setting("holiday_uplift")

    location_factor = location_exposure_factor(project.business_circle_type)
    exposed_customers = float(project.daily_customers) * location_factor

    match_score = category_match_score(project.categories)
    in_store = in_store_conversion_rate(match_score)

    base_order_conv = float(project.conversion_rate)
    subsidy_uplift = elasticity * subsidy_rate
    order_conv = min(1.0, base_order_conv * (1.0 + subsidy_uplift))

    daily_orders = exposed_customers * in_store * order_conv * category_factor
    customer_price = float(project.avg_item_price) * (1.0 - subsidy_rate)
    curves = build_fluctuation_curves(daily_orders, holiday_uplift=holiday_uplift)

    return {
        "exposure_base": float(project.daily_customers),
        "location_factor": location_factor,
        "exposed_customers": exposed_customers,
        "category_match_score": match_score,
        "in_store_conversion_rate": in_store,
        "base_order_conversion_rate": base_order_conv,
        "platform_subsidy_rate": subsidy_rate,
        "price_elasticity": elasticity,
        "subsidy_volume_uplift": subsidy_uplift,
        "order_conversion_rate": order_conv,
        "category_factor": category_factor,
        "daily_orders": daily_orders,
        "customer_unit_price": customer_price,
        "base_unit_price": float(project.avg_item_price),
        "fluctuation_curves": curves,
    }
