"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factors) -> in-store conversion (category match)
    -> order conversion (price sensitivity with platform subsidy and elasticity)

Weekly fluctuation curves are produced with a simplified STL-style decomposition
(trend + seasonal + residual) implemented with the standard library only.
"""
from __future__ import annotations

from ..core.project_models import Project

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

BASE_ORDER_CONVERSION = 0.55      # order conversion at list price
STORE_SUBSIDY_SHARE = 0.5         # share of the platform subsidy borne by the store
SERIES_DAYS = 28                  # four weeks of synthetic daily profile for STL
SEASONAL_PERIOD = 7               # weekly seasonality

LOCATION_EXPOSURE_FACTORS = {
    "commercial": 1.20,
    "residential": 1.00,
    "office": 1.10,
    "university": 1.05,
    "tourist": 1.25,
    "transport": 1.30,
    "community": 0.90,
}

# Relative demand per weekday (index 0 = Monday ... 6 = Sunday)
WEEKLY_PROFILES = {
    "commercial": [0.95, 0.95, 1.00, 1.00, 1.10, 1.30, 1.20],
    "residential": [0.90, 0.90, 0.95, 1.00, 1.15, 1.25, 1.15],
    "office": [1.15, 1.15, 1.15, 1.10, 1.00, 0.60, 0.50],
    "university": [1.00, 1.00, 1.00, 1.00, 1.10, 1.20, 1.10],
    "tourist": [0.85, 0.85, 0.90, 0.95, 1.10, 1.40, 1.35],
    "transport": [1.00, 1.00, 1.00, 1.05, 1.10, 1.10, 1.00],
    "community": [0.90, 0.90, 0.95, 1.00, 1.10, 1.25, 1.20],
}

HOLIDAY_UPLIFT = {
    "commercial": 1.25,
    "residential": 1.15,
    "office": 0.80,
    "university": 1.10,
    "tourist": 1.45,
    "transport": 1.20,
    "community": 1.15,
}

DEFAULT_CIRCLE = "community"


def _normalize_circle(circle_type: str) -> str:
    text = (circle_type or "").strip().lower()
    return text if text in LOCATION_EXPOSURE_FACTORS else DEFAULT_CIRCLE if not text else text


def _category_match(categories: dict) -> float:
    """Category match factor: a more balanced category mix matches demand better."""
    positive = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(positive)
    if total <= 0:
        return 1.0
    shares = [v / total for v in positive]
    diversity = 1.0 - sum(s * s for s in shares)
    match = 0.90 + 0.30 * diversity
    return max(0.80, min(1.10, match))


def _moving_average(values: list, window: int) -> list:
    half = window // 2
    n = len(values)
    out = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        out.append(sum(segment) / len(segment))
    return out


def _stl_decompose(values: list, period: int, iterations: int = 3):
    """Simplified STL-style decomposition returning (trend, seasonal, residual)."""
    n = len(values)
    seasonal = [0.0] * n
    trend = [0.0] * n
    for _ in range(iterations):
        deseasoned = [v - s for v, s in zip(values, seasonal)]
        trend = _moving_average(deseasoned, period)
        detrended = [v - t for v, t in zip(values, trend)]
        phase = []
        for k in range(period):
            points = detrended[k::period]
            phase.append(sum(points) / len(points) if points else 0.0)
        centre = sum(phase) / period
        phase = [p - centre for p in phase]
        seasonal = [phase[i % period] for i in range(n)]
    residual = [v - t - s for v, t, s in zip(values, trend, seasonal)]
    return trend, seasonal, residual


def _weekly_factors(profile: list) -> list:
    """Derive normalized day-of-week factors (mean 1.0) via STL on a synthetic 4-week series."""
    series = [profile[i % SEASONAL_PERIOD] * (1.0 + 0.003 * i) for i in range(SERIES_DAYS)]
    _, seasonal, _ = _stl_decompose(series, SEASONAL_PERIOD)
    level = sum(series) / len(series)
    raw = [1.0 + seasonal[k] / level for k in range(SEASONAL_PERIOD)]
    mean_raw = sum(raw) / len(raw)
    return [r / mean_raw for r in raw]


def predict_daily_orders(project: Project, *,
                         subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
                         price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
                         category_influence: float = DEFAULT_CATEGORY_INFLUENCE) -> dict:
    """Predict average daily orders and related forecast curves for a project."""
    if not 0.0 <= subsidy_rate < 1.0:
        raise ValueError("subsidy_rate must be in [0, 1).")
    if price_elasticity < 0:
        raise ValueError("price_elasticity must be non-negative.")
    if category_influence < 0:
        raise ValueError("category_influence must be non-negative.")

    circle = _normalize_circle(project.business_circle_type)

    # Tier 1: exposure
    location_factor = LOCATION_EXPOSURE_FACTORS.get(circle, 1.0)
    exposure = project.daily_customers * location_factor

    # Tier 2: in-store conversion
    category_match = _category_match(project.categories)
    in_store_conversion = min(1.0, project.conversion_rate * category_match)

    # Tier 3: order conversion with price sensitivity to platform subsidy
    price_ratio = 1.0 - subsidy_rate
    order_conversion = BASE_ORDER_CONVERSION * (price_ratio ** (-price_elasticity))

    predicted = exposure * in_store_conversion * order_conversion * category_influence

    customer_unit_price = project.avg_item_price * price_ratio
    store_unit_revenue = project.avg_item_price * (1.0 - subsidy_rate * STORE_SUBSIDY_SHARE)

    profile = WEEKLY_PROFILES.get(circle, WEEKLY_PROFILES[DEFAULT_CIRCLE])
    factors = _weekly_factors(profile)
    holiday_uplift = HOLIDAY_UPLIFT.get(circle, 1.20)

    fluctuation_curves = {
        "weekday": [round(predicted * factors[d], 2) for d in range(0, 5)],
        "weekend": [round(predicted * factors[d], 2) for d in (5, 6)],
        "holiday": [round(predicted * factors[d] * holiday_uplift, 2) for d in range(SEASONAL_PERIOD)],
    }

    return {
        "predicted_daily_orders": round(predicted, 2),
        "location_factor": location_factor,
        "exposure": round(exposure, 2),
        "category_match": round(category_match, 4),
        "in_store_conversion": round(in_store_conversion, 4),
        "order_conversion": round(order_conversion, 4),
        "customer_unit_price": round(customer_unit_price, 2),
        "store_unit_revenue": round(store_unit_revenue, 2),
        "weekly_factors": [round(f, 4) for f in factors],
        "fluctuation_curves": fluctuation_curves,
        "holiday_uplift": holiday_uplift,
        "parameters": {
            "subsidy_rate": subsidy_rate,
            "price_elasticity": price_elasticity,
            "category_influence": category_influence,
        },
    }
