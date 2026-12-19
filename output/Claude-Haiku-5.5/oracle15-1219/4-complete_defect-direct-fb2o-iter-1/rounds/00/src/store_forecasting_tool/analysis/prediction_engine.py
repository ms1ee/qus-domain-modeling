"""Three-tier order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

from ..core.project_models import Project, normalize_key
from .time_series import build_fluctuation_curves

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
BASE_ORDER_CONVERSION = 0.85

# Exposure multiplier by business district type (location factor).
LOCATION_FACTORS: dict[str, float] = {
    "core_commercial": 1.15,
    "commercial": 1.15,
    "transport_hub": 1.20,
    "tourist": 1.10,
    "office": 1.05,
    "campus": 1.00,
    "residential": 0.95,
    "community": 0.90,
}
DEFAULT_LOCATION_FACTOR = 1.0

# Ideal category composition used to score category match.
CATEGORY_BENCHMARK_MIX: dict[str, float] = {"main": 0.50, "side": 0.25, "beverage": 0.25}
CATEGORY_FACTOR_MIN = 0.8
CATEGORY_FACTOR_MAX = 1.2


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def calculate_location_factor(project: Project) -> float:
    """Exposure factor derived from the business district type."""
    return LOCATION_FACTORS.get(normalize_key(project.business_circle_type), DEFAULT_LOCATION_FACTOR)


def calculate_category_match(categories: dict[str, float]) -> float:
    """Similarity (0..1) between the category mix and the benchmark mix."""
    if not categories:
        return 0.0
    total = sum(max(0.0, float(v)) for v in categories.values())
    if total <= 0:
        return 0.0
    normalized = {normalize_key(k): max(0.0, float(v)) / total for k, v in categories.items()}
    keys = set(normalized) | set(CATEGORY_BENCHMARK_MIX)
    distance = sum(
        abs(normalized.get(key, 0.0) - CATEGORY_BENCHMARK_MIX.get(key, 0.0)) for key in keys
    )
    return _clamp(1.0 - distance / 2.0)


def predict_daily_orders(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> dict:
    """Forecast average daily orders through the three-tier conversion chain.

    Tier 1 - exposure: daily customers scaled by the location factor.
    Tier 2 - in-store conversion: base conversion rate scaled by category match.
    Tier 3 - order conversion: base order conversion lifted by the platform
             subsidy through the price elasticity model
             (lift = 1 + elasticity * subsidy_rate).

    The customer unit price after the platform subsidy is
    ``avg_item_price * (1 - subsidy_rate)``.
    """
    if not 0.0 <= subsidy_rate < 1.0:
        raise ValueError("subsidy_rate must be within [0, 1).")
    if price_elasticity < 0:
        raise ValueError("price_elasticity must be non-negative.")
    if category_influence < 0:
        raise ValueError("category_influence must be non-negative.")

    location_factor = calculate_location_factor(project)
    exposed_customers = max(0.0, float(project.daily_customers)) * location_factor

    category_match = calculate_category_match(project.categories)
    category_factor = CATEGORY_FACTOR_MIN + (CATEGORY_FACTOR_MAX - CATEGORY_FACTOR_MIN) * category_match
    in_store_conversion = _clamp(float(project.conversion_rate) * category_factor)

    subsidy_lift = 1.0 + price_elasticity * subsidy_rate
    order_conversion = _clamp(BASE_ORDER_CONVERSION * subsidy_lift)

    effective_item_price = float(project.avg_item_price) * (1.0 - subsidy_rate)

    predicted_daily_orders = (
        exposed_customers * in_store_conversion * order_conversion * category_influence
    )
    fluctuation_curves = build_fluctuation_curves(predicted_daily_orders, project.business_circle_type)

    return {
        "exposed_customers": round(exposed_customers, 2),
        "location_factor": location_factor,
        "category_match": round(category_match, 4),
        "category_factor": round(category_factor, 4),
        "in_store_conversion": round(in_store_conversion, 4),
        "order_conversion": round(order_conversion, 4),
        "subsidy_rate": subsidy_rate,
        "price_elasticity": price_elasticity,
        "subsidy_lift": round(subsidy_lift, 4),
        "category_influence": category_influence,
        "effective_item_price": round(effective_item_price, 2),
        "predicted_daily_orders": round(predicted_daily_orders, 2),
        "fluctuation_curves": fluctuation_curves,
    }
