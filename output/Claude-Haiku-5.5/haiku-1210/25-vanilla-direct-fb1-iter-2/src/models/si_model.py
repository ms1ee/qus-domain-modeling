"""Susceptible-Infectious (SI) model.

Dynamics (contact-based mass action):
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

import numpy as np

from models.numerics import integrate_rk4
from validation import (
    require_rate,
    validate_initial_conditions,
    validate_population,
    validate_time_parameters,
)

DEFAULT_SI_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """Susceptible-Infectious model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_SI_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        self._validate()

    def _validate(self):
        """Validate all parameters; raises ValueError describing the first problem."""
        self.N = validate_population(self.N)
        self.beta = require_rate("transmission rate beta", self.beta)
        self.r = require_rate("contact rate r", self.r)
        validate_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.dt = validate_time_parameters(self.days, self.dt)

    def _derivatives(self, y):
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation and return daily arrays for S and I (days 0..days)."""
        self._validate()
        y0 = np.array([self.S0, self.I0], dtype=float)
        trajectory = integrate_rk4(self._derivatives, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": trajectory[:, 0],
            "I": trajectory[:, 1],
        }
