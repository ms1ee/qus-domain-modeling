"""Order volume forecasting engine.

Three-tier conversion chain:
  exposure prediction (location factor)
  -> in-store conversion (category match, category influence factor)
  -> order conversion (price sensitivity under platform subsidy).
"""

from __future__ import annotations

from typing import Any

from ..core.project_models import Project
from .time_series import (
    build_fluctuation_curves,
    decompose_stl_like,
    generate_synthetic_daily_series,
)

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Mutable simulation parameters; the CLI may adjust these.
SIMULATION_PARAMS: dict[str, float] = {
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}

BASE_EXPOSURE_RATE = 0.35
BASE_IN_STORE_CONVERSION_RATE = 0.40
DEFAULT_LOCATION_FACTOR = 0.90
LOCATION_EXPOSURE_FACTORS: dict[str, float] = {
    "core": 1.20,
    "mall": 1.15,
    "transport": 1.10,
    "commercial": 1.10,
    "tourist": 1.05,
    "office": 1.00,
    "campus": 0.95,
    "residential": 0.85,
    "community": 0.80,
}

DEFAULT_CATEGORY_APPEAL = 1.0
CATEGORY_APPEAL: dict[str, float] = {
    "combo": 1.15,
    "drink": 1.10,
    "dessert": 1.05,
    "main": 1.00,
    "rice": 1.00,
    "noodle": 1.00,
    "snack": 0.90,
    "breakfast": 0.95,
}


def _keyword_factor(text: str, table: dict[str, float], default: float) -> float:
    key = (text or "").strip().lower()
    for keyword, value in table.items():
        if keyword in key:
            return value
    return default


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_exposure_factor(business_circle_type: str) -> float:
    """Location factor derived from the business district type."""
    return _keyword_factor(business_circle_type, LOCATION_EXPOSURE_FACTORS,
                           DEFAULT_LOCATION_FACTOR)


def compute_exposure_rate(project: Project) -> float:
    """Exposure rate: share of passing customers exposed to the store."""
    return _clamp(BASE_EXPOSURE_RATE * location_exposure_factor(project.business_circle_type),
                  0.0, 1.0)


def compute_category_match(categories: dict[str, float]) -> float:
    """Weighted category appeal score, clamped to a reasonable band."""
    total = sum(r for r in categories.values() if r > 0)
    if total <= 0:
        return 1.0
    score = sum(
        ratio * _keyword_factor(name, CATEGORY_APPEAL, DEFAULT_CATEGORY_APPEAL)
        for name, ratio in categories.items() if ratio > 0
    ) / total
    return _clamp(score, 0.6, 1.3)


def predict_daily_orders(project: Project) -> dict[str, Any]:
    """Forecast average daily orders and order volume fluctuation curves."""
    subsidy_rate = float(SIMULATION_PARAMS["subsidy_rate"])
    elasticity = float(SIMULATION_PARAMS["price_elasticity"])
    influence = float(SIMULATION_PARAMS["category_influence_factor"])

    exposure_rate = compute_exposure_rate(project)
    exposed_customers = project.daily_customers * exposure_rate

    category_match = compute_category_match(project.categories)
    in_store_rate = _clamp(BASE_IN_STORE_CONVERSION_RATE * category_match * influence, 0.0, 1.0)
    in_store_visitors = exposed_customers * in_store_rate

    subsidy_uplift = elasticity * subsidy_rate
    order_conversion = _clamp(project.conversion_rate * (1.0 + subsidy_uplift), 0.0, 1.0)

    base_orders = in_store_visitors * order_conversion
    series = generate_synthetic_daily_series(base_orders)
    decomposition = decompose_stl_like(series)
    curves = build_fluctuation_curves(decomposition)

    return {
        "exposure_rate": round(exposure_rate, 4),
        "exposed_customers": round(exposed_customers, 2),
        "category_match_score": round(category_match, 4),
        "category_influence_factor": influence,
        "in_store_conversion_rate": round(in_store_rate, 4),
        "in_store_visitors": round(in_store_visitors, 2),
        "subsidy_rate": subsidy_rate,
        "price_elasticity": elasticity,
        "subsidy_demand_uplift": round(subsidy_uplift, 4),
        "order_conversion_rate": round(order_conversion, 4),
        "predicted_daily_orders": round(base_orders, 2),
        "fluctuation_curve": curves,
        "decomposition_method": curves["decomposition_method"],
    }
