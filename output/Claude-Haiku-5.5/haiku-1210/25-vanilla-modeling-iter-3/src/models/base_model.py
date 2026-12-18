"""Common infrastructure for the epidemic models.

Contains the :class:`EpidemicModel` base class, a fixed-step fourth-order
Runge-Kutta integrator that returns one state vector per simulated day, and
helpers for numeric, time and compartment parameter validation.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Callable, Dict, Iterable, List, Tuple

import numpy as np

Derivative = Callable[[np.ndarray], np.ndarray]


def to_finite_float(name: str, value) -> float:
    """Convert ``value`` to a finite float or raise ``ValueError`` with a clear message."""
    if value is None or isinstance(value, bool):
        raise ValueError(f"{name} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {value!r}") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    return number


def merge_config(defaults: Mapping, config) -> dict:
    """Return a new dict with ``config`` values overriding ``defaults``."""
    if config is None:
        config = {}
    if not isinstance(config, Mapping):
        raise ValueError(f"config must be a dict or None, got {type(config).__name__}")
    merged = dict(defaults)
    merged.update(config)
    return merged


def parse_numeric(cfg: Mapping, keys: Iterable[str]) -> Tuple[Dict[str, float], List[str]]:
    """Convert the listed config entries to floats, collecting error messages."""
    values: Dict[str, float] = {}
    errors: List[str] = []
    for key in keys:
        if cfg.get(key) is None:
            errors.append(f"missing parameter {key}")
            continue
        try:
            values[key] = to_finite_float(key, cfg[key])
        except ValueError as exc:
            errors.append(f"invalid value: {exc}")
    return values, errors


def validate_time_parameters(days, dt) -> Tuple[int, float]:
    """Validate the simulation length (days) and step size (dt, in days)."""
    days_value = to_finite_float("days", days)
    if days_value <= 0 or days_value != int(days_value):
        raise ValueError(f"days must be a positive integer, got {days!r}")
    dt_value = to_finite_float("dt", dt)
    if not 0.0 < dt_value <= 1.0:
        raise ValueError(f"dt must satisfy 0 < dt <= 1 (days per step), got {dt!r}")
    return int(days_value), dt_value


def time_errors(days, dt) -> List[str]:
    """Return error messages for incorrect time parameters (empty when valid)."""
    try:
        validate_time_parameters(days, dt)
    except ValueError as exc:
        return [f"incorrect time parameter: {exc}"]
    return []


def validate_compartments(total: float, compartments: Mapping[str, float]) -> List[str]:
    """Check initial compartment values against the total population."""
    errors: List[str] = []
    if total <= 0:
        errors.append(f"population N must be positive, got {total:g}")
    for name, value in compartments.items():
        if value < 0:
            errors.append(f"abnormal initial condition: {name}0 must be non-negative, got {value:g}")
        elif total > 0 and value > total:
            errors.append(f"abnormal initial condition: {name}0={value:g} exceeds population N={total:g}")
    if total > 0:
        initial_sum = float(sum(compartments.values()))
        if abs(initial_sum - total) > 1e-6 * total:
            errors.append(
                f"abnormal initial condition: compartments sum to {initial_sum:g} but N={total:g}"
            )
    return errors


def fill_default_susceptible(cfg: dict, other_keys: Iterable[str]) -> dict:
    """Set S0 = N - (other initial compartments) when S0 is not given."""
    if cfg.get("S0") is None:
        try:
            cfg["S0"] = float(cfg["N"]) - sum(float(cfg[key]) for key in other_keys)
        except (KeyError, TypeError, ValueError):
            cfg["S0"] = None
    return cfg


def raise_if_errors(errors: List[str]) -> None:
    """Raise a single ValueError that lists every collected error."""
    if errors:
        raise ValueError("; ".join(errors))


def steps_per_day(dt: float) -> int:
    """Number of integrator sub-steps needed for one simulated day."""
    return max(1, int(round(1.0 / dt)))


def rk4_integrate(derivs: Derivative, y0, days: int, n_steps_per_day: int) -> np.ndarray:
    """Integrate ``dy/dt = derivs(y)`` with classical RK4.

    Returns an array of shape ``(days + 1, n_states)`` holding the state at
    each integer day (day 0 is the initial state). Negative values produced
    by numerical error are clipped to zero.
    """
    state = np.asarray(y0, dtype=float).copy()
    h = 1.0 / n_steps_per_day
    history = np.empty((days + 1, state.size), dtype=float)
    history[0] = state
    for day in range(1, days + 1):
        for _ in range(n_steps_per_day):
            k1 = derivs(state)
            k2 = derivs(state + 0.5 * h * k1)
            k3 = derivs(state + 0.5 * h * k2)
            k4 = derivs(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            state = np.clip(state, 0.0, None)
        history[day] = state
    return history


class EpidemicModel:
    """Base class holding the common simulation-time settings."""

    def __init__(self, name: str, simulation_days, time_step) -> None:
        self.name = name
        self.days, self.dt = validate_time_parameters(simulation_days, time_step)
        self.steps_per_day = steps_per_day(self.dt)

    def integrate(self, derivs: Derivative, y0) -> np.ndarray:
        """Integrate the model ODE and verify that the result is finite."""
        history = rk4_integrate(derivs, y0, self.days, self.steps_per_day)
        if not np.all(np.isfinite(history)):
            raise RuntimeError(f"{self.name}: numerical integration became unstable; reduce dt")
        return history

    def run_simulation(self) -> dict:
        """Run the model; implemented by subclasses."""
        raise NotImplementedError
