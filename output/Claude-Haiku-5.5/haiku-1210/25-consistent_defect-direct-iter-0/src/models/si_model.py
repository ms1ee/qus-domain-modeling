"""Susceptible-Infectious (SI) model.

Equations (per day, Euler-free RK4 integration):
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

import numpy as np

from models._integrator import integrate
from models._validation import (
    check_initial_conditions,
    check_population,
    check_rate,
    check_time,
    derive_susceptible,
    raise_if_errors,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI epidemic model simulated over a number of days."""

    def __init__(self, config=None):
        user = dict(config) if config else {}
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user)
        derive_susceptible(cfg, user, ["I0"])
        self.config = cfg
        self._load()
        self.validate()

    def _load(self):
        """Copy configuration values to attributes with the same names."""
        for key in DEFAULT_CONFIG:
            setattr(self, key, self.config[key])

    def validate(self):
        """Raise ValueError if any parameter is invalid."""
        errors = []
        check_population(self.N, errors)
        check_rate("beta", self.beta, errors)
        check_rate("r", self.r, errors)
        check_time(self.days, self.dt, errors)
        check_initial_conditions({"S0": self.S0, "I0": self.I0}, self.N, errors)
        raise_if_errors(errors, "SIModel")

    def _rhs(self, y):
        """Right-hand side of the SI system."""
        S, I = y
        infection = self.beta * self.r * S * I / self.N
        return np.array([-infection, infection])

    def run_simulation(self):
        """Run the simulation and return daily S and I arrays."""
        self.validate()
        y0 = np.array([self.S0, self.I0], dtype=float)
        y = integrate(self._rhs, y0, int(self.days), float(self.dt))
        return {
            "time": np.arange(int(self.days) + 1, dtype=float),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
        }
