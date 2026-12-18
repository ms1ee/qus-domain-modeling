"""Isolation strategy configurations for the spatial model (PRD 2.4)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class IsolationStrategy:
    """Isolation policy: rates (per day) for exposed and infectious people and duration."""

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    isolation_duration_days: int

    def __post_init__(self):
        if self.exposed_isolation_rate < 0 or self.infectious_isolation_rate < 0:
            raise ValueError("isolation rates must be non-negative")
        if self.isolation_duration_days <= 0:
            raise ValueError("isolation duration must be a positive number of days")

    def apply_to(self, base_config):
        """Return a copy of a spatial-model configuration with this strategy applied."""
        cfg = dict(base_config)
        cfg["v1"] = self.exposed_isolation_rate
        cfg["v2"] = self.infectious_isolation_rate
        cfg["isolation_duration"] = self.isolation_duration_days
        return cfg


NO_ISOLATION = IsolationStrategy("no_isolation", 0.0, 0.0, 14)
EXPOSED_ISOLATION_ONLY = IsolationStrategy("exposed_isolation_only", 1.0 / 5.0, 0.0, 14)
INFECTIOUS_ISOLATION_ONLY = IsolationStrategy("infectious_isolation_only", 0.0, 1.0 / 3.0, 14)
FULL_ISOLATION = IsolationStrategy("full_isolation", 1.0 / 5.0, 1.0 / 3.0, 14)

PREDEFINED_STRATEGIES = (NO_ISOLATION, EXPOSED_ISOLATION_ONLY,
                         INFECTIOUS_ISOLATION_ONLY, FULL_ISOLATION)
