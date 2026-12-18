"""Susceptible-Infectious (SI) model with contact-based transmission.

Dynamics (N: total population, beta: transmission probability, r: contact rate)::

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

import numpy as np

from models.ode_utils import (check_nonnegative, check_positive,
                              check_population_split, check_time_settings,
                              integrate_ode)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Deterministic SI model integrated with a stiff-capable ODE solver."""

    def __init__(self, config=None):
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)

        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        default_s0 = self.N - self.I0
        self.S0 = check_nonnegative("S0", user_config.get("S0", default_s0))
        check_population_split(self.N, S=self.S0, I=self.I0)
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])

    def _rhs(self, t, y):
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with arrays "time", "S", "I" of length days + 1.
        """
        y = integrate_ode(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": np.ascontiguousarray(y[:, 0]),
            "I": np.ascontiguousarray(y[:, 1]),
        }
