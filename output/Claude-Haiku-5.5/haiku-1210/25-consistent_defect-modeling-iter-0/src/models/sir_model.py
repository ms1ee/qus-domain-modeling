"""Susceptible-Infectious-Recovered (SIR) model with parameter validation."""

from __future__ import annotations

import logging
import math
import time

import numpy as np

from config import SIR_PARAMS
from models.common import current_params, fill_initial_condition, merge_config, rk4_integrate
from validation import ParameterValidator, raise_on_errors

logger = logging.getLogger(__name__)


class SIRModel:
    """SIR model.

    dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.
    The basic reproduction number is R0 = beta/gamma. gamma = 0 is valid and
    reduces the model to the SI model (R0 is then infinite).
    """

    name = "SIR"
    _KEYS = ("N", "beta", "gamma", "S0", "I0", "R0", "days", "dt")

    def __init__(self, config=None):
        self.config = merge_config(SIR_PARAMS, config)
        fill_initial_condition(self.config, config or {}, "S0", "N", ("I0", "R0"))
        for key, value in self.config.items():
            setattr(self, key, value)
        self.validate()
        self.basic_reproduction_number = self.compute_basic_reproduction_number()

    def validate(self) -> None:
        """Raise ValueError listing every detected parameter anomaly."""
        params = current_params(self, self._KEYS)
        errors = ParameterValidator().validate(
            params, rates=("beta", "gamma"), initial=("S0", "I0", "R0")
        )
        raise_on_errors(errors)

    def compute_basic_reproduction_number(self) -> float:
        """Return R0 = beta/gamma, or infinity when gamma = 0 (edge case)."""
        if self.gamma == 0:
            logger.warning("gamma=0: SIR reduces to the SI model; R0 is infinite")
            return math.inf
        return float(self.beta) / float(self.gamma)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        s, i, _ = y[0], y[1], y[2]
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays "S", "I", "R" and "time"."""
        start = time.perf_counter()
        self.validate()
        days = int(self.days)
        traj = rk4_integrate(self._rhs, [self.S0, self.I0, self.R0], days, self.dt)
        return {
            "time": np.arange(days + 1),
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
            "basic_reproduction_number": self.basic_reproduction_number,
            "runtime_seconds": time.perf_counter() - start,
        }
