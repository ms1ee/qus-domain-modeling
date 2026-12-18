"""Isolation strategy configuration for the spatial model."""

from dataclasses import dataclass

from models.base import validate_non_negative, validate_positive


@dataclass(frozen=True)
class IsolationStrategy:
    """A named set of isolation rates and duration.

    isolationRateQ: isolation rate used by the compartmental isolation model.
    exposedIsolationRate: per-day probability scale v1 for isolating exposed people.
    infectiousIsolationRate: per-day probability scale v2 for isolating infectious people.
    isolationDurationDays: number of days an individual stays isolated.
    """

    name: str
    isolationRateQ: float
    exposedIsolationRate: float
    infectiousIsolationRate: float
    isolationDurationDays: int

    def __post_init__(self):
        """Validate the strategy parameters."""
        if not self.name:
            raise ValueError("strategy name must be non-empty")
        validate_non_negative("isolationRateQ", self.isolationRateQ)
        validate_non_negative("exposedIsolationRate", self.exposedIsolationRate)
        validate_non_negative("infectiousIsolationRate", self.infectiousIsolationRate)
        validate_positive("isolationDurationDays", self.isolationDurationDays)

    def to_spatial_config(self):
        """Return the keys understood by SpatialBrownianModel."""
        return {
            "v1": self.exposedIsolationRate,
            "v2": self.infectiousIsolationRate,
            "isolation_duration": self.isolationDurationDays,
        }


PRESET_STRATEGIES = (
    IsolationStrategy("no_isolation", 0.0, 0.0, 0.0, 14),
    IsolationStrategy("exposed_isolation", 0.0, 1.0 / 5.0, 0.0, 14),
    IsolationStrategy("infectious_isolation", 0.0, 0.0, 1.0 / 3.0, 14),
    IsolationStrategy("combined_isolation", 0.0, 1.0 / 5.0, 1.0 / 3.0, 14),
)
