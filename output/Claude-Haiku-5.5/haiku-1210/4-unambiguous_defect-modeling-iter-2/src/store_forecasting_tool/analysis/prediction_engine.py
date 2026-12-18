"""Three-tier order volume forecasting with STL-style fluctuation curves.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity with platform subsidy).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.project_models import Project

DAYS_PER_MONTH = 30
BASE_ORDER_CONVERSION = 0.85
MAX_SUBSIDY_LIFT = 0.5
LOCATION_EXPOSURE_FACTORS: dict[str, float] = {
    "commercial": 1.30,
    "transport hub": 1.40,
    "office": 1.20,
    "tourist": 1.25,
    "university": 1.10,
    "residential": 1.00,
}
CATEGORY_APPEAL: dict[str, float] = {
    "main meals": 1.00,
    "rice noodles": 1.05,
    "set meals": 1.08,
    "snacks": 0.95,
    "drinks": 1.10,
    "desserts": 1.00,
    "fast food": 1.03,
    "hot pot": 1.06,
    "barbecue": 1.04,
}
DEFAULT_CATEGORY_APPEAL = 1.0
WEEKDAY_PATTERN = (0.92, 0.90, 0.94, 0.96, 1.05, 1.20, 1.10)  # Monday .. Sunday
HOLIDAY_MULTIPLIER = 1.35
HISTORY_WEEKS = 8
WEEKLY_TREND_GROWTH = 0.01
CURVE_PERIOD = 7


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_exposure_factor(project: Project) -> float:
    """Exposure multiplier derived from the business district type."""
    return LOCATION_EXPOSURE_FACTORS.get(project.business_circle_type.strip().lower(), 1.0)


def category_match_factor(project: Project) -> float:
    """Category match: weighted category appeal times the category influence factor."""
    weights = project.normalized_categories()
    if not weights:
        return 1.0
    appeal = sum(
        share * CATEGORY_APPEAL.get(name.strip().lower(), DEFAULT_CATEGORY_APPEAL)
        for name, share in weights.items()
    )
    return appeal * project.category_influence_factor


def effective_unit_price(project: Project) -> float:
    """Customer unit price after the platform subsidy is applied."""
    return project.avg_item_price * (1.0 - project.platform_subsidy_rate)


def order_conversion_rate(project: Project) -> float:
    """Order conversion driven by price sensitivity.

    A subsidy lowers the customer price by ``subsidy_rate``; with price elasticity
    ``e`` the quantity demanded rises by ``e * subsidy_rate``.
    """
    lift = min(project.price_elasticity * project.platform_subsidy_rate, MAX_SUBSIDY_LIFT)
    return clamp(BASE_ORDER_CONVERSION * (1.0 + lift), 0.0, 1.0)


def stl_decompose(series: pd.Series, period: int = CURVE_PERIOD) -> dict[str, pd.Series]:
    """Multiplicative seasonal-trend decomposition (STL-style).

    The trend is a centred moving average over one full period, the seasonal
    profile is the mean detrended ratio per position in the cycle (normalised to
    mean 1), and the residual is what remains.
    """
    values = pd.Series(series, dtype=float).reset_index(drop=True)
    trend = values.rolling(window=period, center=True, min_periods=1).mean()
    detrended = values / trend
    positions = pd.Series(np.arange(len(values)) % period)
    profile = detrended.groupby(positions).mean()
    profile = profile / profile.mean()
    seasonal = positions.map(profile).astype(float)
    residual = values / (trend * seasonal)
    return {
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
        "seasonal_profile": profile,
    }


def build_history_series(weeks: int = HISTORY_WEEKS) -> pd.Series:
    """Synthetic daily order index starting on a Monday, used to learn the weekly cycle."""
    days = weeks * CURVE_PERIOD
    values = [
        WEEKDAY_PATTERN[i % CURVE_PERIOD] * (1.0 + WEEKLY_TREND_GROWTH * i / CURVE_PERIOD)
        for i in range(days)
    ]
    return pd.Series(values, index=pd.date_range("2024-01-01", periods=days, freq="D"))


def build_fluctuation_curve(predicted_daily_orders: float) -> dict:
    """Order volume fluctuation curves for weekdays, weekends and holidays."""
    decomposition = stl_decompose(build_history_series(), CURVE_PERIOD)
    profile = decomposition["seasonal_profile"].reindex(range(CURVE_PERIOD)).to_numpy(dtype=float)
    weekly_factors = [float(value) for value in profile]
    weekday_factor = float(np.mean(profile[0:5]))
    weekend_factor = float(np.mean(profile[5:7]))
    return {
        "weekly_factors": weekly_factors,
        "weekly_orders": [predicted_daily_orders * factor for factor in weekly_factors],
        "weekday_factor": weekday_factor,
        "weekend_factor": weekend_factor,
        "holiday_factor": HOLIDAY_MULTIPLIER,
        "fluctuation_curve": {
            "weekday": predicted_daily_orders * weekday_factor,
            "weekend": predicted_daily_orders * weekend_factor,
            "holiday": predicted_daily_orders * HOLIDAY_MULTIPLIER,
        },
    }


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders through the three-tier conversion chain."""
    location_factor = location_exposure_factor(project)
    exposure = max(0.0, project.daily_customers) * location_factor

    category_factor = category_match_factor(project)
    in_store_rate = clamp(project.conversion_rate * category_factor, 0.0, 1.0)

    order_rate = order_conversion_rate(project)
    predicted = exposure * in_store_rate * order_rate

    curve = build_fluctuation_curve(predicted)
    return {
        "exposure": exposure,
        "location_exposure_factor": location_factor,
        "in_store_conversion_rate": in_store_rate,
        "category_match_factor": category_factor,
        "order_conversion_rate": order_rate,
        "platform_subsidy_rate": project.platform_subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "category_influence_factor": project.category_influence_factor,
        "effective_unit_price": effective_unit_price(project),
        "predicted_daily_orders": predicted,
        "predicted_monthly_orders": predicted * DAYS_PER_MONTH,
        "weekday_orders": curve["fluctuation_curve"]["weekday"],
        "weekend_orders": curve["fluctuation_curve"]["weekend"],
        "holiday_orders": curve["fluctuation_curve"]["holiday"],
        "fluctuation_curve": curve["fluctuation_curve"],
        "weekly_factors": curve["weekly_factors"],
        "weekly_orders": curve["weekly_orders"],
    }
