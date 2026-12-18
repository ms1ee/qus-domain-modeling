"""Susceptible-Infectious (SI) model.

Equations (N = S + I constant):
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

import logging

import numpy as np

from config import SI_DEFAULTS
from models.integrator import rk4_integrate
from validation import (
    check_days,
    check_non_negative,
    check_positive,
    check_population_split,
    check_result_consistency,
    check_time_step,
)

logger = logging.getLogger(__name__)


class SIModel:
    """SI epidemic model with transmission rate beta and contact rate r."""

    def __init__(self, config=None):
        params = dict(SI_DEFAULTS)
        if config is not None:
            params.update(config)
        self.N = check_positive("N", params["N"])
        self.beta = check_non_negative("beta", params["beta"])
        self.r = check_non_negative("r", params["r"])
        self.S0 = check_non_negative("S0", params["S0"])
        self.I0 = check_non_negative("I0", params["I0"])
        self.days = check_days(params["days"])
        self.dt = check_time_step(params["dt"])
        check_population_split(self.N, {"S0": self.S0, "I0": self.I0})

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        infection = self.beta * self.r * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays "S" and "I" with one value per day (0..days)."""
        traj = rk4_integrate(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        result = {"S": traj[:, 0], "I": traj[:, 1]}
        check_result_consistency(result, total=self.N)
        return result
