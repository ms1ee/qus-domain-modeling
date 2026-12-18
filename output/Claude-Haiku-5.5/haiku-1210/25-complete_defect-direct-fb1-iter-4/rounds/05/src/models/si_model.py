"""Susceptible-Infectious (SI) model.

Transmission term: new infections per day = beta * r * S * I / N, where beta
is the per-contact transmission probability and r the contact rate.
"""
import numpy as np

from models.numerics import (check_nonnegative, check_population,
                             check_positive, check_time_settings, euler_daily)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI epidemic model integrated with an explicit Euler scheme."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config is not None:
            cfg.update(dict(config))
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.r = check_nonnegative("r", cfg["r"])
        self.S0 = check_nonnegative("S0", cfg["S0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        check_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.days, self.dt = check_time_settings(cfg["days"], cfg["dt"])

    def _rhs(self, state):
        """Right-hand side of the SI equations."""
        susceptible, infectious = state
        new_infections = self.beta * self.r * susceptible * infectious / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Run the simulation and return daily S and I arrays (day 0..days)."""
        trajectory = euler_daily(self._rhs, [self.S0, self.I0],
                                 self.days, self.dt)
        return {
            "time": np.arange(self.days + 1),
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
        }
