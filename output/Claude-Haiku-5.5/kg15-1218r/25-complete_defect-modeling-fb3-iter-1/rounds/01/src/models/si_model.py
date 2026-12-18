"""Susceptible-Infectious (SI) model with contact-based transmission.

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N

where beta is the transmission probability per contact, r the contact rate and
N the total population.
"""

import numpy as np

from models.base import merge_config, rk4_integrate
from validation import (
    require_non_negative,
    require_population_split,
    require_positive_int,
    require_time_step,
)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI epidemic model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.name = "SI"
        self.N = require_positive_int("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.contact_rate = require_non_negative("r", cfg["r"])
        self.initial_susceptible = require_non_negative("S0", cfg["S0"])
        self.initial_infectious = require_non_negative("I0", cfg["I0"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_time_step("dt", cfg["dt"])
        require_population_split(
            self.N,
            {"S0": self.initial_susceptible, "I0": self.initial_infectious},
        )

    def _derivative(self, y):
        """Right-hand side of the SI equations for state ``y = [S, I]``."""
        s, i = y
        new_infections = self.beta * self.contact_rate * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Simulate the model.

        Returns a dict with numpy arrays "time", "S" and "I" (one value per
        day from day 0 to day ``days``).
        """
        y0 = [self.initial_susceptible, self.initial_infectious]
        trajectory = rk4_integrate(self._derivative, y0, self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
        }
