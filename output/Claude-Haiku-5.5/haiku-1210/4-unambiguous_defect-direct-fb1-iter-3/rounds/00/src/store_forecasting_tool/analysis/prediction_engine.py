"""Three-tier order volume forecasting engine."""

from __future__ import annotations

from typing import Any, Dict, Tuple

from ..core.project_models import Project
from .time_series import build_weekly_profile

ORDER_BASE_CONVERSION = 0.5
HOLIDAY_MULTIPLIER = 1.35
DEFAULT_LOCATION_FACTOR = 1.0

# Location exposure factors keyed by business district type keywords (English and Chinese)
LOCATION_FACTORS: Tuple[Tuple[str, float], ...] = (
    ("transport", 1.20),
    ("transit", 1.20),
    ("tourism", 1.15),
    ("tourist", 1.15),
    ("commercial", 1.10),
    ("office", 1.05),
    ("university", 1.00),
    ("campus", 1.00),
    ("community", 0.95),
    ("residential", 0.90),
    ("交通", 1.20),
    ("旅游", 1.15),
    ("商业", 1.10),
    ("写字楼", 1.05),
    ("高校", 1.00),
    ("社区", 0.95),
    ("住宅", 0.90),
)


def clamp(value: float, low: float, high: float) -> float:
    """Clamp a value into [low, high]."""
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = (business_circle_type or "").lower()
    for keyword, factor in LOCATION_FACTORS:
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match_score(categories: Dict[str, float]) -> float:
    """Category match score in [0.8, 1.2]; a diversified menu matches better (lower HHI)."""
    ratios = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(ratios)
    if total <= 0:
        return 0.8
    hhi = sum((r / total) ** 2 for r in ratios)
    return 0.8 + 0.4 * (1.0 - hhi)


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast daily orders through exposure -> in-store conversion -> order conversion."""
    exposure_factor = location_factor(project.business_circle_type)
    exposure = max(0.0, project.daily_customers) * exposure_factor

    category_match = category_match_score(project.categories)
    in_store_conversion = clamp(project.conversion_rate * category_match, 0.0, 1.0)

    subsidy = clamp(project.platform_subsidy_rate, 0.0, 0.5)
    elasticity = max(0.0, project.price_elasticity)
    price_factor = (1.0 - subsidy) ** (-elasticity)
    customer_unit_price = project.avg_item_price * (1.0 - subsidy)
    order_conversion = clamp(ORDER_BASE_CONVERSION * price_factor, 0.0, 1.0)

    category_factor = max(0.0, project.category_influence_factor)
    base_daily_orders = exposure * in_store_conversion * order_conversion * category_factor

    profile = build_weekly_profile(base_daily_orders, HOLIDAY_MULTIPLIER)

    return {
        "exposure": exposure,
        "location_factor": exposure_factor,
        "category_match": category_match,
        "in_store_conversion": in_store_conversion,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "price_factor": price_factor,
        "customer_unit_price": customer_unit_price,
        "order_conversion": order_conversion,
        "category_influence_factor": category_factor,
        "base_daily_orders": base_daily_orders,
        "predicted_daily_orders": profile["average"],
        "daily_orders_by_period": {
            "weekday": profile["weekday"],
            "weekend": profile["weekend"],
            "holiday": profile["holiday"],
        },
        "day_labels": profile["day_labels"],
        "weekly_curve": profile["weekly_curve"],
    }
