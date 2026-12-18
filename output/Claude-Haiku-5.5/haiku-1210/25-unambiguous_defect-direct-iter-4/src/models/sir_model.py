"""Susceptible-Infected-Recovered (SIR) model."""

import numpy as np

from config import get_parameters
from models.ode_utils import rk4_integrate
from validation import (
    require_nonnegative,
    require_positive,
    require_positive_int,
    require_population_split,
)


class SIRModel:
    """SIR model: dS/dt = -beta*S*I/N, dI/dt = beta*S*I/N - gamma*I, dR/dt = gamma*I.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    Invalid parameters (negative beta, zero or negative gamma, inconsistent
    initial counts) raise ValueError with a descriptive message.
    """

    def __init__(self, config=None):
        cfg = get_parameters("sir", config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0 = require_nonnegative("R0", cfg["R0"])
        require_population_split(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.config = cfg

    @property
    def basic_reproduction_number(self):
        """Basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, y):
        """Right-hand side of the SIR equations."""
        susceptible, infected, _ = y
        new_infections = self.beta * susceptible * infected / self.N
        recoveries = self.gamma * infected
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Simulate and return arrays S, I, R (and time) for days 0..days."""
        traj = rk4_integrate(self._rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
            "R": traj[:, 2],
        }
