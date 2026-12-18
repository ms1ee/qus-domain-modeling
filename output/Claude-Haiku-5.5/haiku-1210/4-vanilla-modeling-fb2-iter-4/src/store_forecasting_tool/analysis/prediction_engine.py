"""Three-stage order volume forecast: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

from typing import Any, Dict, Mapping

from ..core.project_models import DEFAULT_CATEGORY_INFLUENCE
from .time_series import build_fluctuation_profile, normalise_period_coefficients

BASE_IN_STORE_RATE = 0.60
CATEGORY_MATCH_MIN = 0.70
CATEGORY_MATCH_MAX = 1.30

# (keywords, exposure factor) - first match wins
LOCATION_FACTOR_RULES = (
    (("transport", "subway", "station", "交通", "地铁"), 1.20),
    (("commercial", "mall", "shopping", "商业", "商圈"), 1.15),
    (("tourist", "scenic", "景区", "旅游"), 1.12),
    (("university", "campus", "school", "学校", "高校"), 1.08),
    (("office", "business", "写字楼", "办公"), 1.10),
    (("residential", "community", "住宅", "社区"), 0.95),
)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    text = str(business_circle_type).lower()
    for keywords, factor in LOCATION_FACTOR_RULES:
        if any(keyword in text for keyword in keywords):
            return factor
    return 1.0


def category_match_score(categories: Mapping[str, float], influence_factors: Mapping[str, float]) -> float:
    """Proportion-weighted category influence, normalised around 1.0."""
    total = sum(max(0.0, float(r)) for r in categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(
        max(0.0, float(ratio)) * float(influence_factors.get(name, DEFAULT_CATEGORY_INFLUENCE))
        for name, ratio in categories.items()
    ) / total
    return clamp(weighted, CATEGORY_MATCH_MIN, CATEGORY_MATCH_MAX)


def predict_daily_orders(project) -> Dict[str, Any]:
    """Forecast average daily orders and fluctuation by time period."""
    location = location_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * location

    category_match = category_match_score(project.categories, project.category_influence_factors)
    in_store_rate = clamp(BASE_IN_STORE_RATE * category_match, 0.0, 1.0)
    in_store_visitors = exposure * in_store_rate

    subsidy = float(project.platform_subsidy_rate)
    elasticity = float(project.price_elasticity)
    subsidy_multiplier = max(0.0, 1.0 + elasticity * subsidy)
    order_rate = clamp(float(project.conversion_rate) * subsidy_multiplier, 0.0, 1.0)

    predicted_orders = in_store_visitors * order_rate
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)

    profile = build_fluctuation_profile()
    coefficients = normalise_period_coefficients(profile["period_index"])
    period_orders = {name: predicted_orders * value for name, value in coefficients.items()}

    weekly = profile["weekly_index"]
    weekly_mean = sum(weekly) / len(weekly)
    weekly_curve = [predicted_orders * value / weekly_mean for value in weekly]

    return {
        "location_factor": location,
        "exposure": exposure,
        "category_match": category_match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "order_conversion_rate": order_rate,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "subsidy_demand_multiplier": subsidy_multiplier,
        "customer_unit_price": customer_unit_price,
        "predicted_daily_orders": predicted_orders,
        "time_period_coefficients": coefficients,
        "time_period_orders": period_orders,
        "weekly_labels": list(profile["labels"]),
        "weekly_fluctuation_curve": weekly_curve,
    }
