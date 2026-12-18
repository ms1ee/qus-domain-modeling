"""Susceptible-Infectious (SI) model."""

from __future__ import annotations

import time

import numpy as np

from config import SI_PARAMS
from models.common import current_params, fill_initial_condition, merge_config, rk4_integrate
from validation import ParameterValidator, raise_on_errors


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N and dI/dt = beta*r*S*I/N."""

    name = "SI"
    _KEYS = ("N", "beta", "r", "S0", "I0", "days", "dt")

    def __init__(self, config=None):
        self.config = merge_config(SI_PARAMS, config)
        fill_initial_condition(self.config, config or {}, "S0", "N", ("I0",))
        for key, value in self.config.items():
            setattr(self, key, value)
        self.validate()

    def validate(self) -> None:
        """Raise ValueError if any parameter is invalid."""
        params = current_params(self, self._KEYS)
        errors = ParameterValidator().validate(
            params, rates=("beta", "r"), initial=("S0", "I0")
        )
        raise_on_errors(errors)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, i = y[0], y[1]
        infection = self.beta * self.r * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays "S", "I" (and "time") per day."""
        start = time.perf_counter()
        self.validate()
        days = int(self.days)
        traj = rk4_integrate(self._rhs, [self.S0, self.I0], days, self.dt)
        return {
            "time": np.arange(days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "runtime_seconds": time.perf_counter() - start,
        }
