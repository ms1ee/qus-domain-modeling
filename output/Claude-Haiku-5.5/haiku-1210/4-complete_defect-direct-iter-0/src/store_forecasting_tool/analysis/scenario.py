"""Adjustable scenario settings shared by the forecasting and cost engines."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ScenarioSettings:
    """User-adjustable operating scenario.

    subsidy_rate: platform subsidy share of the list price borne by the platform;
        lowers the customer unit price and lifts demand via price elasticity.
    price_elasticity: price elasticity coefficient of demand.
    category_influence_factor: multiplier simulating category structure changes.
    """

    subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence_factor: float = 1.0

    def validate(self) -> None:
        if not 0.0 <= self.subsidy_rate < 0.5:
            raise ValueError("subsidy_rate must be within [0, 0.5)")
        if not 0.1 <= self.price_elasticity <= 5.0:
            raise ValueError("price_elasticity must be within [0.1, 5.0]")
        if not 0.1 <= self.category_influence_factor <= 3.0:
            raise ValueError("category_influence_factor must be within [0.1, 3.0]")


SCENARIO = ScenarioSettings()


def get_scenario() -> ScenarioSettings:
    """Return the active scenario settings object."""
    return SCENARIO


def reset_scenario() -> None:
    """Restore default scenario values."""
    defaults = ScenarioSettings()
    SCENARIO.subsidy_rate = defaults.subsidy_rate
    SCENARIO.price_elasticity = defaults.price_elasticity
    SCENARIO.category_influence_factor = defaults.category_influence_factor
