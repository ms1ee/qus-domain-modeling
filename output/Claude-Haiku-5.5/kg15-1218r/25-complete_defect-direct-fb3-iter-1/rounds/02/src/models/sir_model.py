"""Susceptible-Infectious-Recovered (SIR) model.

Equations:  dS/dt = -beta*S*I/N,  dI/dt = beta*S*I/N - gamma*I,  dR/dt = gamma*I.
"""

import numpy as np

from config import DEFAULT_SIR_CONFIG
from models.common import (check_days, derive_susceptible, integrate_rk4,
                           merge_config, steps_per_day)
from validation import (check_nonnegative, check_positive,
                        check_population_balance)


class SIRModel:
    """Deterministic SIR model. The config key R0 is the initial recovered count."""

    def __init__(self, config=None):
        user_config = {} if config is None else config
        cfg = merge_config(DEFAULT_SIR_CONFIG, user_config)
        cfg = derive_susceptible(cfg, user_config, ("I0", "R0"))
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.initial_recovered = check_nonnegative("R0", cfg["R0"])
        check_population_balance(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered}
        )
        self.days = check_days(cfg["days"])
        self.dt = check_positive("dt", cfg["dt"])
        steps_per_day(self.dt)
        self.S = None
        self.I = None
        self.R = None

    def basic_reproduction_number(self):
        """Return the basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def run_simulation(self):
        """Run the simulation and return {"S", "I", "R"} arrays (days + 1 values)."""
        beta, gamma, population = self.beta, self.gamma, self.N

        def rhs(y):
            s, i, _r = y
            new_cases = beta * s * i / population
            return np.array([-new_cases, new_cases - gamma * i, gamma * i])

        y0 = [self.S0, self.I0, self.initial_recovered]
        trajectory = integrate_rk4(rhs, y0, self.days, self.dt)
        self.S = trajectory[:, 0].copy()
        self.I = trajectory[:, 1].copy()
        self.R = trajectory[:, 2].copy()
        return {"S": self.S.copy(), "I": self.I.copy(), "R": self.R.copy()}
