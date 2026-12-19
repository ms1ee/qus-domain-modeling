"""SIR (Susceptible-Infectious-Recovered) model.

dS/dt = -beta * S * I / N
dI/dt = beta * S * I / N - gamma * I
dR/dt = gamma * I

The basic reproduction number is reported as R0 = beta / gamma, as
specified by the PRD.
"""

import numpy as np

from models.base import merge_config, rk4_integrate
from validation import (check_days, check_dt, check_nonnegative,
                        check_population, check_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "I0": 1,
    "R0": 0,
    "S0": None,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """Susceptible-Infectious-Recovered model integrated with RK4.

    ``R0`` in the configuration is the initial number of recovered
    individuals; the basic reproduction number is available as
    ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.I0 - self.R0
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        check_population(self.N, {"S0": self.S0, "I0": self.I0,
                                  "R0": self.R0})
        self.days = check_days(cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivatives(self, t, y):
        """Right-hand side of the SIR ODE system."""
        s_pop, i_pop, _ = y
        infection = self.beta * s_pop * i_pop / self.N
        return np.array([-infection,
                         infection - self.gamma * i_pop,
                         self.gamma * i_pop])

    def run_simulation(self):
        """Run the simulation.

        Returns a dict with "time", "S", "I" and "R" arrays (days 0..days).
        """
        y = rk4_integrate(self._derivatives,
                          [self.S0, self.I0, self.R0],
                          self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
            "R": y[:, 2].copy(),
        }
