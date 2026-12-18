"""Susceptible-Infectious-Recovered (SIR) epidemic model."""

import numpy as np

from models._common import (
    check_days,
    check_non_negative,
    check_population,
    check_positive,
    merge_config,
)
from models._integrator import check_time_step, integrate_daily

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model with transmission rate beta and recovery rate gamma.

    The configuration key R0 denotes the initial number of recovered
    individuals. The basic reproduction number is available through
    basic_reproduction_number().
    """

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0_init = check_non_negative("R0", cfg["R0"])
        self.days = check_days(cfg["days"])
        self.dt = check_time_step(cfg["dt"])
        check_population(self.N, S=self.S0, I=self.I0, R=self.R0_init)

    def basic_reproduction_number(self):
        """Return the basic reproduction number R0 = beta / gamma."""
        return self.beta / self.gamma

    def _rhs(self, t, y):
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self):
        """Run the simulation and return daily S, I and R arrays."""
        y = integrate_daily(
            self._rhs, [self.S0, self.I0, self.R0_init], self.days, self.dt
        )
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": y[:, 0].copy(),
            "I": y[:, 1].copy(),
            "R": y[:, 2].copy(),
        }
