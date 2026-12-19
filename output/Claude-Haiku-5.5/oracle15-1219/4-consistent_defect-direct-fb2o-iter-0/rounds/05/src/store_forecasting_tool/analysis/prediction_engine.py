"""Order volume forecasting engine.

Conversion chain:
    exposure (traffic x location factor)
      -> in-store conversion (baseline conversion x category match x influence factor)
      -> order conversion (base order rate x subsidy-driven price elasticity effect)
"""

from __future__ import annotations

from ..core.project_models import Project
from .time_series import (
    build_fluctuation_curves,
    simulate_daily_history,
    stl_decompose,
)

LOCATION_FACTORS = {
    "transport": 1.30,
    "tourist": 1.25,
    "commercial": 1.20,
    "office": 1.15,
    "university": 1.10,
    "residential": 1.00,
    "community": 0.95,
}
DEFAULT_LOCATION_FACTOR = 1.0
BASE_ORDER_CONVERSION = 0.85
CATEGORY_MATCH_MIN = 0.90
CATEGORY_MATCH_SPAN = 0.20
FORECAST_DAYS = 364
RANDOM_SEED = 20240101
BAND_MIN = 0.05
BAND_MAX = 0.30


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def normalized_categories(categories: dict) -> dict[str, float]:
    """Return category shares that sum to 1, ignoring non-positive entries."""
    cleaned = {}
    for name, ratio in dict(categories or {}).items():
        value = float(ratio)
        if value > 0:
            cleaned[str(name).strip()] = value
    total = sum(cleaned.values())
    if total <= 0:
        return {}
    return {name: value / total for name, value in cleaned.items()}


def location_factor(project: Project) -> float:
    """Exposure multiplier derived from the business district type."""
    text = str(project.business_circle_type).lower()
    for key, factor in LOCATION_FACTORS.items():
        if key in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match_score(categories: dict) -> float:
    """Category match score: richer category mixes match customer choice better."""
    shares = normalized_categories(categories)
    if not shares:
        return CATEGORY_MATCH_MIN
    concentration = sum(share * share for share in shares.values())
    diversity = 1.0 - concentration
    return CATEGORY_MATCH_MIN + CATEGORY_MATCH_SPAN * diversity


def customer_unit_price(project: Project) -> float:
    """Customer-facing unit price after the platform subsidy."""
    return float(project.avg_item_price) * (1.0 - float(project.platform_subsidy_rate))


def subsidy_demand_multiplier(project: Project) -> float:
    """Demand uplift from a subsidy-driven price drop: 1 + elasticity x subsidy rate."""
    return 1.0 + float(project.price_elasticity) * float(project.platform_subsidy_rate)


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders with a two-tier conversion model and STL curves."""
    loc = location_factor(project)
    exposure = float(project.daily_customers) * loc

    cat_match = category_match_score(project.categories)
    cat_factor = cat_match * float(project.category_influence_factor)
    in_store_rate = _clamp(float(project.conversion_rate) * cat_factor)

    multiplier = subsidy_demand_multiplier(project)
    order_rate = _clamp(BASE_ORDER_CONVERSION * multiplier)

    predicted = exposure * in_store_rate * order_rate

    history = simulate_daily_history(predicted, days=FORECAST_DAYS, seed=RANDOM_SEED)
    decomposition = stl_decompose(history, period=7)
    curves = build_fluctuation_curves(history, decomposition, predicted)

    mean_hist = float(history.mean())
    resid_std = float(decomposition["resid"].std())
    band = resid_std / mean_hist if mean_hist > 0 and resid_std == resid_std else 0.10
    band = _clamp(band, BAND_MIN, BAND_MAX)

    return {
        "location_factor": loc,
        "exposure": exposure,
        "category_match_score": cat_match,
        "category_influence_factor": float(project.category_influence_factor),
        "in_store_conversion_rate": in_store_rate,
        "subsidy_demand_multiplier": multiplier,
        "order_conversion_rate": order_rate,
        "customer_unit_price": customer_unit_price(project),
        "predicted_daily_orders": predicted,
        "orders_low": predicted * (1 - band),
        "orders_high": predicted * (1 + band),
        "fluctuation_curves": curves["day_types"],
        "seasonal_index": curves["weekly_seasonal_index"],
    }
