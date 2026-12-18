"""Isolation strategy definitions used by the spatial Brownian model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass
class IsolationStrategy:
    """Isolation policy: per-day rates for isolating exposed and infectious people.

    ``duration_days`` is the length of each isolation period in days.
    """

    name: str
    exposed_isolation_rate: float
    infectious_isolation_rate: float
    duration_days: int

    def __post_init__(self) -> None:
        for label, rate in (
            ("exposed_isolation_rate", self.exposed_isolation_rate),
            ("infectious_isolation_rate", self.infectious_isolation_rate),
        ):
            if not 0.0 <= float(rate) <= 1.0:
                raise ValueError(f"{label} must lie in [0, 1], got {rate}")
        if int(self.duration_days) < 0:
            raise ValueError("duration_days must be non-negative")
        self.duration_days = int(self.duration_days)


def default_strategies() -> List[IsolationStrategy]:
    """Four strategies used to analyse the inhibition effect of isolation."""
    return [
        IsolationStrategy("no_isolation", 0.0, 0.0, 0),
        IsolationStrategy("exposed_isolation", 1.0 / 5.0, 0.0, 14),
        IsolationStrategy("infectious_isolation", 0.0, 1.0 / 3.0, 14),
        IsolationStrategy("combined_isolation", 1.0 / 5.0, 1.0 / 3.0, 14),
    ]
