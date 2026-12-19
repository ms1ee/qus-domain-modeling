"""Base class and numerical helpers shared by all epidemic models.

Time is measured in days. Each model integrates its ODE system with a
fixed-step classical fourth-order Runge-Kutta scheme whose step is the model
time step ``dt`` (a fraction of a day); the state is recorded once per day.
"""

from __future__ import annotations

import math
from typing import Callable, Mapping

import numpy as np

DerivativeFunction = Callable[[np.ndarray], np.ndarray]


class EpidemicModel:
    """Common attributes and parameter validation for epidemic models."""

    def __init__(self, name: str, population_size, simulation_days, time_step=1.0) -> None:
        self.name = str(name)
        self.population_size = self.to_int("N", population_size)
        self.simulation_days = self.to_int("days", simulation_days)
        self.time_step = self.to_float("dt", time_step)
        if self.population_size <= 0:
            raise ValueError(
                f"{self.name}: total population N must be positive, got {self.population_size}"
            )
        if self.simulation_days <= 0:
            raise ValueError(
                f"{self.name}: simulation days must be positive, got {self.simulation_days}"
            )
        if not 0.0 < self.time_step <= 1.0:
            raise ValueError(
                f"{self.name}: time step dt must lie in (0, 1] days, got {self.time_step}"
            )

    # ------------------------------------------------------------------
    # Parameter validation helpers
    # ------------------------------------------------------------------
    @staticmethod
    def to_float(name: str, value) -> float:
        """Convert ``value`` to a finite float or raise ValueError."""
        try:
            result = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"parameter {name} must be a number, got {value!r}") from exc
        if not math.isfinite(result):
            raise ValueError(f"parameter {name} must be finite, got {value!r}")
        return result

    @classmethod
    def to_int(cls, name: str, value) -> int:
        """Convert ``value`` to an integer or raise ValueError."""
        number = cls.to_float(name, value)
        if not number.is_integer():
            raise ValueError(f"parameter {name} must be an integer, got {value!r}")
        return int(number)

    @classmethod
    def check_rate(cls, name: str, value, allow_zero: bool = False) -> float:
        """Validate a rate parameter; zero is allowed only when requested."""
        number = cls.to_float(name, value)
        if number < 0.0 or (number == 0.0 and not allow_zero):
            qualifier = "non-negative" if allow_zero else "positive"
            raise ValueError(f"parameter {name} must be {qualifier}, got {number}")
        return number

    @staticmethod
    def check_initial_conditions(values: Mapping[str, float], population: float) -> None:
        """Ensure initial compartments are non-negative and sum to at most N."""
        for name, value in values.items():
            if value < 0.0:
                raise ValueError(f"initial value {name} must be non-negative, got {value}")
        total = float(sum(values.values()))
        if total > population * (1.0 + 1e-9) + 1e-6:
            raise ValueError(
                f"initial compartments sum to {total}, which exceeds population N={population}"
            )

    # ------------------------------------------------------------------
    # Numerical integration
    # ------------------------------------------------------------------
    def rk4_integrate(
        self,
        derivative: DerivativeFunction,
        y0,
        days: int | None = None,
        dt: float | None = None,
    ) -> np.ndarray:
        """Integrate an ODE system and return one state row per day.

        Args:
            derivative: Function mapping a state vector to its time derivative.
            y0: Initial state vector.
            days: Number of simulated days (defaults to ``simulation_days``).
            dt: Step size in days (defaults to ``time_step``).

        Returns:
            Array of shape ``(days + 1, len(y0))`` for days 0 .. days.

        Raises:
            ValueError: On invalid arguments or numerical blow-up.
        """
        days = self.simulation_days if days is None else int(days)
        dt = self.time_step if dt is None else float(dt)
        if days <= 0:
            raise ValueError("number of simulation days must be positive")
        if not 0.0 < dt <= 1.0:
            raise ValueError("time step dt must lie in (0, 1]")

        steps_per_day = max(1, int(round(1.0 / dt)))
        h = 1.0 / steps_per_day
        y = np.asarray(y0, dtype=float).copy()
        trajectory = np.empty((days + 1, y.size), dtype=float)
        trajectory[0] = y
        for day in range(1, days + 1):
            for _ in range(steps_per_day):
                k1 = derivative(y)
                k2 = derivative(y + 0.5 * h * k1)
                k3 = derivative(y + 0.5 * h * k2)
                k4 = derivative(y + h * k3)
                y = np.maximum(y + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4), 0.0)
            if not np.all(np.isfinite(y)):
                raise ValueError(f"{self.name}: numerical integration diverged on day {day}")
            trajectory[day] = y
        return trajectory

    def run_simulation(self):
        """Run the model; implemented by subclasses."""
        raise NotImplementedError("subclasses must implement run_simulation")
