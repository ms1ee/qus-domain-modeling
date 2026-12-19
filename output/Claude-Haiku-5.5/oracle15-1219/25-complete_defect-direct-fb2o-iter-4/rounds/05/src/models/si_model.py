"""SI (Susceptible-Infectious) model.

dS/dt = -beta * r * S * I / N
dI/dt = +beta * r * S * I / N
"""

import numpy as np

from models.base import merge_config, rk4_integrate
from validation import (check_dt, check_days, check_nonnegative,
                        check_population, check_positive)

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
    """Susceptible-Infectious model integrated with RK4."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        check_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])

    def _derivatives(self, t, y):
        """Right-hand side of the SI ODE system."""
        s_pop, i_pop = y
        new_infections = self.beta * self.r * s_pop * i_pop / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with "time", "S" and "I" arrays (days 0..days).
        """
        y = rk4_integrate(self._derivatives, [self.S0, self.I0],
                          self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
        }
