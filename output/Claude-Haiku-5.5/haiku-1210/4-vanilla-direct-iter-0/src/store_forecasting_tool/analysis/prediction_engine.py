"""Order volume forecasting: exposure -> in-store conversion -> order conversion.

Also applies platform subsidy / price elasticity and category influence factors,
and produces weekday / weekend / holiday order curves via STL decomposition.
"""

from __future__ import annotations

from typing import Dict

from ..core.benchmarks import (
    BASE_ORDER_CONVERSION,
    BENCHMARK_CATEGORY_DIVERSITY,
    BENCHMARK_PRICE,
    LOCATION_FACTORS,
)
from ..core.project_models import Project
from .stl_decomposition import stl_decompose

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Synthetic demand pattern used to derive period curves (Mon..Sun).
SYNTHETIC_WEEKS = 8
DAY_OF_WEEK_PATTERN = (0.90, 0.90, 0.95, 1.00, 1.10, 1.25, 1.20)
SYNTHETIC_HOLIDAY_DAYS = frozenset({21, 22, 23, 49})
SYNTHETIC_HOLIDAY_UPLIFT = 1.30

_DEFAULT_SCENARIO: Dict[str, float] = {
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}
_scenario: Dict[str, float] = dict(_DEFAULT_SCENARIO)


def set_scenario(
    subsidy_rate: float = None,
    price_elasticity: float = None,
    category_influence_factor: float = None,
) -> Dict[str, float]:
    """Update the scenario parameters used by predict_daily_orders."""
    if subsidy_rate is not None:
        if not 0.0 <= float(subsidy_rate) <= 0.5:
            raise ValueError("Subsidy rate must be within [0, 0.5].")
        _scenario["subsidy_rate"] = float(subsidy_rate)
    if price_elasticity is not None:
        if not 0.0 <= float(price_elasticity) <= 5.0:
            raise ValueError("Price elasticity must be within [0, 5].")
        _scenario["price_elasticity"] = float(price_elasticity)
    if category_influence_factor is not None:
        if not 0.1 <= float(category_influence_factor) <= 5.0:
            raise ValueError("Category influence factor must be within [0.1, 5].")
        _scenario["category_influence_factor"] = float(category_influence_factor)
    return dict(_scenario)


def get_scenario() -> Dict[str, float]:
    """Return a copy of the current scenario parameters."""
    return dict(_scenario)


def reset_scenario() -> Dict[str, float]:
    """Restore default scenario parameters."""
    _scenario.update(_DEFAULT_SCENARIO)
    return dict(_scenario)


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier for a business district type."""
    return LOCATION_FACTORS.get(str(business_circle_type).strip().lower(), 1.0)


def category_diversity(categories: Dict[str, float]) -> float:
    """Simpson-style diversity index (1 - sum of squared shares)."""
    positive = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(positive)
    if total <= 0:
        return 0.0
    return 1.0 - sum((v / total) ** 2 for v in positive)


def category_match_score(categories: Dict[str, float]) -> float:
    """Category match score in [0, 1] relative to the benchmark menu diversity."""
    return min(1.0, category_diversity(categories) / BENCHMARK_CATEGORY_DIVERSITY)


def build_period_order_curves(base_daily_orders: float) -> Dict[str, object]:
    """Derive weekday, weekend and holiday order curves with STL decomposition."""
    n_days = SYNTHETIC_WEEKS * 7
    observed = []
    buckets = {"weekday": [], "weekend": [], "holiday": []}
    for day in range(n_days):
        dow = day % 7
        is_holiday = day in SYNTHETIC_HOLIDAY_DAYS
        value = DAY_OF_WEEK_PATTERN[dow] * (SYNTHETIC_HOLIDAY_UPLIFT if is_holiday else 1.0)
        observed.append(value)
        if is_holiday:
            buckets["holiday"].append(day)
        elif dow >= 5:
            buckets["weekend"].append(day)
        else:
            buckets["weekday"].append(day)

    decomposition = stl_decompose(observed, period=7)
    fitted = [t + s for t, s in zip(decomposition["trend"], decomposition["seasonal"])]
    overall = sum(fitted) / n_days if n_days else 1.0
    if overall <= 0:
        overall = 1.0

    def _mean(indexes, series):
        return sum(series[i] for i in indexes) / len(indexes)

    weekday_mult = _mean(buckets["weekday"], fitted) / overall
    weekend_mult = _mean(buckets["weekend"], fitted) / overall
    if buckets["holiday"]:
        ratios = [
            observed[i] / fitted[i] for i in buckets["holiday"] if fitted[i] != 0
        ]
        holiday_ratio = sum(ratios) / len(ratios) if ratios else 1.0
        holiday_mult = _mean(buckets["holiday"], fitted) / overall * holiday_ratio
    else:
        holiday_mult = weekend_mult

    multipliers = {
        "weekday": float(weekday_mult),
        "weekend": float(weekend_mult),
        "holiday": float(holiday_mult),
    }
    curves = {key: float(base_daily_orders * value) for key, value in multipliers.items()}
    return {"period_multipliers": multipliers, "period_order_curves": curves}


def predict_daily_orders(project: Project) -> Dict[str, object]:
    """Predict average daily orders through the three-tier conversion chain."""
    scenario = get_scenario()
    price = float(project.avg_item_price)
    subsidy_rate = float(scenario["subsidy_rate"])
    elasticity = float(scenario["price_elasticity"])
    category_factor = float(scenario["category_influence_factor"])

    # Tier 1: exposure predicted from location factors
    loc = location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * loc

    # Tier 2: in-store conversion based on category match
    match = category_match_score(project.categories)
    in_store_rate = min(1.0, float(project.conversion_rate) * (0.8 + 0.2 * match))
    in_store_visits = exposure * in_store_rate

    # Tier 3: order conversion based on price sensitivity and platform subsidy
    if price > 0:
        price_sensitivity = (BENCHMARK_PRICE / price) ** (0.1 * elasticity)
        price_sensitivity = min(1.5, max(0.5, price_sensitivity))
    else:
        price_sensitivity = 1.0
    subsidy_uplift = elasticity * subsidy_rate
    order_rate = min(1.0, BASE_ORDER_CONVERSION * price_sensitivity * (1.0 + subsidy_uplift))
    orders_before_category = in_store_visits * order_rate

    predicted = orders_before_category * category_factor
    customer_unit_price = price * (1.0 - subsidy_rate)
    curves = build_period_order_curves(predicted)

    return {
        "location_factor": loc,
        "exposure_visits": exposure,
        "category_match_score": match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visits": in_store_visits,
        "price_sensitivity_factor": price_sensitivity,
        "order_conversion_rate": order_rate,
        "orders_before_category_factor": orders_before_category,
        "category_influence_factor": category_factor,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": elasticity,
        "subsidy_uplift": subsidy_uplift,
        "customer_unit_price": customer_unit_price,
        "predicted_daily_orders": float(predicted),
        "period_multipliers": curves["period_multipliers"],
        "period_order_curves": curves["period_order_curves"],
    }
