"""Susceptible-Infectious (SI) model.

dS/dt = -beta * r * S * I / N
dI/dt =  beta * r * S * I / N
"""

import numpy as np

from .common import (require_days, require_nonnegative, require_population_sum,
                     require_positive, require_time_step, rk4_daily)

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
    """SI epidemic model with simulation over a fixed number of days."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.r = require_nonnegative("r", cfg["r"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        require_population_sum(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = require_days(cfg["days"])
        self.dt = require_time_step(cfg["dt"])
        self.S = None
        self.I = None

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation and return daily S and I arrays (day 0..days)."""
        traj = rk4_daily(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        self.S = traj[:, 0].copy()
        self.I = traj[:, 1].copy()
        return {"S": self.S, "I": self.I, "time": np.arange(self.days + 1)}
