"""Susceptible-Infectious (SI) model."""

import numpy as np

from models.base import (integrate_rk4, require_nonnegative,
                         require_positive, require_time_settings)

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
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config is not None:
            cfg.update(config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.r = require_nonnegative("r", cfg["r"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        if self.S0 + self.I0 > self.N + 1e-9:
            raise ValueError("S0 + I0 must not exceed N")
        self.days, self.dt = require_time_settings(cfg["days"], cfg["dt"])

    def _derivative(self, t, y):
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self):
        """Integrate the model; returns arrays S and I (one per day)."""
        traj = integrate_rk4(self._derivative, [self.S0, self.I0],
                             self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
