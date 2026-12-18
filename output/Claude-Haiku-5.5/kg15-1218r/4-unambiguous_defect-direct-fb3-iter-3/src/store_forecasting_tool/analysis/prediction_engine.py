"""Order volume forecasting: exposure -> in-store conversion -> order conversion."""

from __future__ import annotations

import math
from typing import Dict, Optional

from ..core.project_models import Project
from .model_config import ModelSettings
from .time_series import build_weekly_fluctuation

BASE_CATEGORY_MATCH = 0.85
CATEGORY_MATCH_RANGE = 0.30
MAX_SUBSIDY_RATE = 0.50


def _normalize_type(value: str) -> str:
    return str(value).strip().lower().replace(" ", "_").replace("-", "_")


def exposure_factor(project: Project, settings: ModelSettings) -> float:
    """Location-based exposure multiplier from business district type."""
    return float(settings.exposure_factors.get(_normalize_type(project.business_circle_type), 1.0))


def category_match_factor(categories: Dict[str, float]) -> float:
    """Category match multiplier from the diversity (normalised entropy) of the category mix.

    A balanced multi-category menu matches more in-store demand than a single category.
    """
    ratios = [max(0.0, float(v)) for v in categories.values()]
    total = sum(ratios)
    if total <= 0 or len(ratios) < 2:
        return BASE_CATEGORY_MATCH
    probabilities = [r / total for r in ratios if r > 0]
    entropy = -sum(p * math.log(p) for p in probabilities)
    diversity = entropy / math.log(len(ratios))
    diversity = min(1.0, max(0.0, diversity))
    return BASE_CATEGORY_MATCH + CATEGORY_MATCH_RANGE * diversity


def predict_daily_orders(project: Project, settings: Optional[ModelSettings] = None) -> dict:
    """Predict average daily orders and their weekday/weekend/holiday fluctuation."""
    settings = settings or ModelSettings()

    # Tier 1: exposure prediction (location factors).
    exp_factor = exposure_factor(project, settings)
    exposed_customers = max(0.0, float(project.daily_customers)) * exp_factor

    # Tier 2: in-store conversion rate (category match).
    cat_factor = category_match_factor(project.categories)
    instore_rate = min(1.0, settings.base_instore_rate * cat_factor)
    in_store_visitors = exposed_customers * instore_rate

    # Tier 3: order conversion rate (price sensitivity under platform subsidy).
    subsidy = min(max(float(settings.subsidy_rate), 0.0), MAX_SUBSIDY_RATE)
    effective_price = float(project.avg_item_price) * (1.0 - subsidy)
    demand_uplift = 1.0 + float(settings.price_elasticity) * subsidy
    order_rate = min(1.0, max(0.0, float(project.conversion_rate)) * demand_uplift)

    category_influence = max(0.0, float(settings.category_influence))
    predicted = in_store_visitors * order_rate * category_influence

    fluctuation = build_weekly_fluctuation(predicted, settings.holiday_multiplier)

    return {
        "predicted_daily_orders": float(predicted),
        "exposed_customers": float(exposed_customers),
        "in_store_visitors": float(in_store_visitors),
        "exposure_factor": float(exp_factor),
        "category_match_factor": float(cat_factor),
        "instore_conversion_rate": float(instore_rate),
        "order_conversion_rate": float(order_rate),
        "subsidy_rate": float(subsidy),
        "price_elasticity": float(settings.price_elasticity),
        "demand_uplift": float(demand_uplift),
        "effective_unit_price": float(effective_price),
        "category_influence": float(category_influence),
        "weekday_orders": float(fluctuation["weekday_orders"]),
        "weekend_orders": float(fluctuation["weekend_orders"]),
        "holiday_orders": float(fluctuation["holiday_orders"]),
        "weekly_fluctuation": dict(fluctuation["weekly_curve"]),
        "seasonal_profile": dict(fluctuation["seasonal_profile"]),
    }
