"""Adjustable forecasting and financial parameters shared across the package."""
from dataclasses import dataclass, fields


@dataclass
class ForecastSettings:
    """Mutable global settings. The CLI may adjust them at runtime."""

    platform_subsidy_rate: float = 0.05      # platform subsidy applied to customer unit price
    price_elasticity: float = 1.5            # price elasticity coefficient of order volume
    category_influence: float = 1.0          # multiplier for category structure impact on orders
    base_order_conversion: float = 0.90      # baseline in-store-visitor -> order conversion
    days_per_month: int = 30                 # used to convert daily figures to monthly
    depreciation_months: int = 36            # equipment depreciation horizon


FORECAST_SETTINGS = ForecastSettings()


def reset_settings() -> None:
    """Restore all settings to their default values."""
    defaults = ForecastSettings()
    for f in fields(ForecastSettings):
        setattr(FORECAST_SETTINGS, f.name, getattr(defaults, f.name))
