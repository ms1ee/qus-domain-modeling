"""Susceptible-Infectious (SI) model with mass-action contact transmission.

Equations:  dS/dt = -beta * r * S * I / N,   dI/dt = beta * r * S * I / N.
"""

import numpy as np

from config import DEFAULT_SI_CONFIG
from models.common import (check_days, derive_susceptible, integrate_rk4,
                           merge_config, steps_per_day)
from validation import (check_nonnegative, check_positive,
                        check_population_balance)


class SIModel:
    """Deterministic SI model integrated with RK4 on a daily grid."""

    def __init__(self, config=None):
        user_config = {} if config is None else config
        cfg = merge_config(DEFAULT_SI_CONFIG, user_config)
        cfg = derive_susceptible(cfg, user_config, ("I0",))
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        check_population_balance(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        steps_per_day(self.dt)
        self.S = None
        self.I = None

    def run_simulation(self):
        """Run the simulation and return {"S": array, "I": array} (days + 1 values)."""
        rate = self.beta * self.r / self.N

        def rhs(y):
            s, i = y
            new_cases = rate * s * i
            return np.array([-new_cases, new_cases])

        trajectory = integrate_rk4(rhs, [self.S0, self.I0], self.days, self.dt)
        self.S = trajectory[:, 0].copy()
        self.I = trajectory[:, 1].copy()
        return {"S": self.S.copy(), "I": self.I.copy()}
