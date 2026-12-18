"""Susceptible-Infectious (SI) model."""

import numpy as np

from config import get_parameters
from models.ode_utils import rk4_integrate
from validation import (
    require_nonnegative,
    require_positive,
    require_positive_int,
    require_population_split,
)


class SIModel:
    """SI model with contact-driven transmission.

    dS/dt = -beta * r * S * I / N,  dI/dt = beta * r * S * I / N
    Config keys: N, beta, r, S0, I0, days, dt.
    """

    def __init__(self, config=None):
        cfg = get_parameters("si", config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.r = require_nonnegative("r", cfg["r"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        require_population_split(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.config = cfg

    def _rhs(self, y):
        """Right-hand side of the SI equations."""
        susceptible, infected = y
        new_cases = self.beta * self.r * susceptible * infected / self.N
        return np.array([-new_cases, new_cases])

    def run_simulation(self):
        """Simulate and return arrays S, I (and time) for days 0..days."""
        traj = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
        }
