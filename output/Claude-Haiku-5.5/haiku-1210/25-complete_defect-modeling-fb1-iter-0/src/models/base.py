"""Common base class, configuration merging and parameter validation helpers."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional

import numpy as np


@dataclass
class ModelParameters:
    """Container for the core parameters of a compartmental model."""

    beta: float = 0.0
    gamma: float = 0.0
    sigma: float = 0.0
    contact_rate: float = 0.0
    isolation_rate_q: float = 0.0
    hospitalization_rate_delta_i: float = 0.0
    recovery_rate_gamma_i: float = 0.0
    brownian_intensity: float = 0.0


def merge_config(defaults: Mapping[str, Any], config: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Merge a user configuration over defaults; ``None`` means all defaults."""
    if config is None:
        return dict(defaults)
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping or None")
    merged = dict(defaults)
    merged.update(config)
    return merged


def require_number(name: str, value: Any) -> float:
    """Convert value to a finite float or raise ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got bool")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return number


def require_positive(name: str, value: Any, allow_zero: bool = False) -> float:
    """Validate a strictly positive (or non-negative when allow_zero) number."""
    number = require_number(name, value)
    if allow_zero:
        if number < 0:
            raise ValueError(f"{name} must be >= 0, got {value!r}")
    elif number <= 0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    return number


def require_int(name: str, value: Any, minimum: int = 1) -> int:
    """Validate an integer value not less than minimum."""
    number = require_number(name, value)
    if not float(number).is_integer() or number < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}, got {value!r}")
    return int(number)


def require_time_step(dt: Any) -> float:
    """Validate a time step in day units: 0 < dt <= 1."""
    number = require_number("dt", dt)
    if not 0.0 < number <= 1.0:
        raise ValueError(f"dt must satisfy 0 < dt <= 1 (days), got {dt!r}")
    return number


def require_compartment_sum(name: str, total: float, parts: Mapping[str, float], rel_tol: float = 1e-6) -> None:
    """Check that compartments add up to the total population."""
    total_parts = float(sum(parts.values()))
    if abs(total_parts - total) > rel_tol * max(abs(total), 1.0):
        raise ValueError(f"{name}: compartments sum to {total_parts}, expected {total}")


class Model:
    """Abstract base for all epidemic models."""

    def __init__(self, name: str, total_population: Any, simulation_days: Any) -> None:
        self.name = str(name)
        self.N = require_positive("total population N", total_population)
        self.days = require_int("simulation days", simulation_days, minimum=1)

    @property
    def simulation_days(self) -> int:
        """Number of simulated days."""
        return self.days

    @property
    def total_population(self) -> float:
        """Total population N."""
        return self.N

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the model; implemented by subclasses."""
        raise NotImplementedError
