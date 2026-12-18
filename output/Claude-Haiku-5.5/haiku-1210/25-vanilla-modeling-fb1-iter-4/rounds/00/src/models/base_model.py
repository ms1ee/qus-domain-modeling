"""Shared base class and fixed-step Runge-Kutta integrator for epidemic models."""
from __future__ import annotations

from typing import Callable

import numpy as np


class CompartmentModel:
    """Base class holding attributes common to all compartment models."""

    def __init__(self, name: str, population_size: int, simulation_days: int, time_step: float) -> None:
        self.name = name
        self.population_size = int(population_size)
        self.N = int(population_size)
        self.simulation_days = int(simulation_days)
        self.time_step = float(time_step)

    def run_simulation(self) -> dict:
        """Run the simulation; implemented by subclasses."""
        raise NotImplementedError


def steps_per_day(time_step: float) -> int:
    """Number of integrator sub-steps per simulated day for a step ``time_step``."""
    step = float(time_step)
    if not (0.0 < step <= 1.0):
        raise ValueError(f"time step must satisfy 0 < dt <= 1, got {time_step}")
    return max(1, int(round(1.0 / step)))


def time_axis(days: int) -> np.ndarray:
    """Return the daily time axis 0..days."""
    return np.arange(int(days) + 1, dtype=float)


def rk4_integrate(
    derivative: Callable[[np.ndarray], np.ndarray],
    initial_state,
    days: int,
    time_step: float,
    lower_bound: float | None = 0.0,
) -> np.ndarray:
    """Integrate dy/dt = derivative(y) with classical RK4.

    The state is recorded once per day. The effective sub-step is 1/round(1/dt)
    days, which keeps the solver stable for the step sizes used in this project.
    Returns an array of shape (days + 1, n_states).
    """
    steps = steps_per_day(time_step)
    h = 1.0 / steps
    state = np.asarray(initial_state, dtype=float).copy()
    history = np.zeros((int(days) + 1, state.size))
    history[0] = state
    for day in range(1, int(days) + 1):
        for _ in range(steps):
            k1 = derivative(state)
            k2 = derivative(state + 0.5 * h * k1)
            k3 = derivative(state + 0.5 * h * k2)
            k4 = derivative(state + h * k3)
            state = state + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
            if lower_bound is not None:
                # Compartment counts cannot become negative.
                state = np.maximum(state, lower_bound)
        history[day] = state
    return history
