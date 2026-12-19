"""Adjustable model parameters shared by the analysis modules."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ModelSettings:
    """Model parameters that users can adjust from the CLI."""

    subsidy_rate: float = 0.05            # platform subsidy rate applied to unit price
    price_elasticity: float = 1.5         # price elasticity coefficient
    category_influence: float = 1.0       # category structure influence factor on orders
    base_in_store_rate: float = 0.25      # base exposure-to-visit conversion
    holiday_multiplier: float = 1.35      # holiday demand multiplier vs. average day
    operating_days_per_month: int = 30
    depreciation_months: int = 36         # equipment depreciation horizon


_SETTINGS = ModelSettings()


def get_settings() -> ModelSettings:
    """Return the current model settings instance."""
    return _SETTINGS


def reset_settings() -> None:
    """Restore default model settings."""
    global _SETTINGS
    _SETTINGS = ModelSettings()
