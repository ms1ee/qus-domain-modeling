"""User-adjustable scenario settings shared by the analysis engines."""

from __future__ import annotations

from dataclasses import dataclass, fields


@dataclass
class ScenarioSettings:
    """Scenario parameters that the user can adjust from the CLI."""

    subsidy_rate: float = 0.05          # platform subsidy rate applied to customer unit price
    price_elasticity: float = 1.5       # price elasticity coefficient of demand
    category_influence: float = 1.0     # multiplier simulating category structure changes
    holiday_uplift: float = 1.25        # demand uplift assumed on holidays (history model)
    depreciation_months: int = 36       # straight-line depreciation horizon
    days_per_month: int = 30            # operating days used for monthly conversion


_SETTINGS = ScenarioSettings()


def get_settings() -> ScenarioSettings:
    """Return the current global scenario settings object."""
    return _SETTINGS


def update_settings(**kwargs) -> ScenarioSettings:
    """Update one or more settings after validating their ranges."""
    valid = {f.name for f in fields(ScenarioSettings)}
    for key, value in kwargs.items():
        if key not in valid:
            raise KeyError(f"unknown setting: {key}")
        if key == "subsidy_rate" and not (0.0 <= float(value) < 0.5):
            raise ValueError("subsidy_rate must be in [0, 0.5)")
        if key == "price_elasticity" and float(value) < 0:
            raise ValueError("price_elasticity must be >= 0")
        if key == "category_influence" and float(value) <= 0:
            raise ValueError("category_influence must be > 0")
        if key == "holiday_uplift" and float(value) <= 0:
            raise ValueError("holiday_uplift must be > 0")
        if key in ("depreciation_months", "days_per_month") and int(value) <= 0:
            raise ValueError(f"{key} must be a positive integer")
        current = getattr(_SETTINGS, key)
        setattr(_SETTINGS, key, type(current)(value))
    return _SETTINGS


def reset_settings() -> ScenarioSettings:
    """Restore default scenario settings."""
    defaults = ScenarioSettings()
    for f in fields(ScenarioSettings):
        setattr(_SETTINGS, f.name, getattr(defaults, f.name))
    return _SETTINGS
