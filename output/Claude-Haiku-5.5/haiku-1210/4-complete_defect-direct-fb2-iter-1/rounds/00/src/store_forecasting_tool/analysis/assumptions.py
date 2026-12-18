"""Forecast assumptions, location/category factors and industry parameters."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace


@dataclass(frozen=True)
class ForecastAssumptions:
    subsidy_rate: float = 0.05          # platform subsidy rate on unit price
    price_elasticity: float = 1.5       # price elasticity coefficient
    category_influence: float = 1.0     # category structure influence factor
    order_conversion_base: float = 0.85  # base order conversion rate
    weekend_lift: float = 0.25          # weekend demand lift used to build the history
    holiday_lift: float = 0.40          # holiday demand lift used to build the history
    days_per_month: int = 30
    depreciation_years: float = 5.0
    bulk_purchase_threshold: float = 150.0      # daily orders for ingredient bulk tier
    bulk_ingredient_discount: float = 0.05      # ingredient cost reduction in bulk tier
    delivery_subsidy_threshold: float = 200.0   # daily orders for delivery subsidy tier
    delivery_fee_reduction: float = 0.20        # platform fee reduction in subsidy tier


ASSUMPTION_LIMITS: dict[str, tuple[float, float]] = {
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.1, 3.0),
    "order_conversion_base": (0.05, 1.0),
    "weekend_lift": (0.0, 1.0),
    "holiday_lift": (0.0, 2.0),
}

LOCATION_FACTORS: dict[str, float] = {
    "transport_hub": 1.30,
    "tourist": 1.25,
    "commercial": 1.20,
    "office": 1.15,
    "university": 1.10,
    "residential": 1.00,
    "community": 0.95,
}

CATEGORY_WEIGHTS: dict[str, float] = {
    "main_dish": 1.00,
    "staple": 0.95,
    "side_dish": 1.00,
    "snack": 1.10,
    "drink": 1.15,
    "dessert": 1.05,
    "combo": 1.20,
    "breakfast": 0.90,
}

_CURRENT = ForecastAssumptions()


def normalize_key(text: str) -> str:
    return str(text).strip().lower().replace(" ", "_").replace("-", "_")


def location_factor(circle_type: str) -> float:
    """Exposure multiplier based on business district type."""
    return LOCATION_FACTORS.get(normalize_key(circle_type), 1.0)


def category_weight(category: str) -> float:
    """In-store conversion weight of a category (default 1.0)."""
    return CATEGORY_WEIGHTS.get(normalize_key(category), 1.0)


def get_assumptions() -> ForecastAssumptions:
    return _CURRENT


def update_assumptions(**changes: float) -> ForecastAssumptions:
    """Update forecast assumptions with range checking.

    Raises:
        ValueError: on unknown names or out-of-range values.
    """
    global _CURRENT
    valid = {f.name for f in fields(ForecastAssumptions)}
    clean: dict[str, float] = {}
    for key, value in changes.items():
        if key not in valid:
            raise ValueError(f"Unknown assumption: {key}")
        number = float(value)
        if key in ASSUMPTION_LIMITS:
            low, high = ASSUMPTION_LIMITS[key]
            if not (low <= number <= high):
                raise ValueError(f"{key} must be between {low} and {high}.")
        clean[key] = number
    _CURRENT = replace(_CURRENT, **clean)
    return _CURRENT


def reset_assumptions() -> ForecastAssumptions:
    global _CURRENT
    _CURRENT = ForecastAssumptions()
    return _CURRENT
