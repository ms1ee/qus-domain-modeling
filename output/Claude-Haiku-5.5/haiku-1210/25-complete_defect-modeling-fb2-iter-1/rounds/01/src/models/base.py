"""Shared validation helpers and the RK4 integrator used by the compartment models."""

from __future__ import annotations

import math

import numpy as np


def check_non_negative(name: str, value) -> float:
    """Convert ``value`` to float and require a finite, non-negative number.

    Raises:
        ValueError: if the value is not numeric, not finite or negative.
    """
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric, got {value!r}") from exc
    if not math.isfinite(number) or number < 0.0:
        raise ValueError(f"{name} must be a finite non-negative number, got {value!r}")
    return number


def check_positive(name: str, value) -> float:
    """Like :func:`check_non_negative` but require a strictly positive number."""
    number = check_non_negative(name, value)
    if number == 0.0:
        raise ValueError(f"{name} must be strictly positive, got {value!r}")
    return number


def check_integer_days(name: str, value) -> int:
    """Validate a positive whole number of days and return it as int."""
    number = check_positive(name, value)
    rounded = round(number)
    if abs(number - rounded) > 1e-9:
        raise ValueError(f"{name} must be a whole number of days, got {value!r}")
    return int(rounded)


def check_time_step(value) -> float:
    """Validate the time step in days: positive and not larger than one day."""
    step = check_positive("dt", value)
    if step > 1.0:
        raise ValueError(f"dt must not exceed 1 day, got {value!r}")
    return step


def rk4_step(rhs, state: np.ndarray, step: float) -> np.ndarray:
    """Advance ``state`` by one classical fourth-order Runge-Kutta step."""
    k1 = rhs(state)
    k2 = rhs(state + 0.5 * step * k1)
    k3 = rhs(state + 0.5 * step * k2)
    k4 = rhs(state + step * k3)
    return state + step / 6.0 * (k1 + 2.0 * k2 + 2.0 * k3 + k4)


class Model:
    """Base class for deterministic compartment models.

    Attributes:
        name: model label.
        simulation_days: number of simulated days (output has days + 1 points).
        time_step: integration step in days (must be <= 1).
    """

    def __init__(self, name: str, simulation_days, time_step=1.0) -> None:
        self.name = str(name)
        self.simulation_days = check_integer_days("simulation_days", simulation_days)
        self.time_step = check_time_step(time_step)
        # Integrate with 1/time_step RK4 sub-steps per day so that outputs fall on whole days.
        self.steps_per_day = max(1, int(round(1.0 / self.time_step)))
        self.step_size = 1.0 / self.steps_per_day

    def integrate(self, rhs, initial_state) -> np.ndarray:
        """Integrate ``rhs`` from ``initial_state`` and sample the state once per day.

        Returns:
            Array of shape (simulation_days + 1, n_compartments).

        Raises:
            ValueError: if the initial state is invalid or the solution diverges.
        """
        state = np.asarray(initial_state, dtype=float).copy()
        if state.ndim != 1 or not np.all(np.isfinite(state)) or np.any(state < 0.0):
            raise ValueError(f"{self.name}: initial state must be finite and non-negative")
        history = np.empty((self.simulation_days + 1, state.size), dtype=float)
        history[0] = state
        for day in range(1, self.simulation_days + 1):
            for _ in range(self.steps_per_day):
                state = rk4_step(rhs, state, self.step_size)
            state = np.maximum(state, 0.0)
            if not np.all(np.isfinite(state)):
                raise ValueError(f"{self.name}: numerical solution diverged on day {day}")
            history[day] = state
        return history

    def time_axis(self) -> np.ndarray:
        """Return the day index array 0..simulation_days."""
        return np.arange(self.simulation_days + 1, dtype=float)
