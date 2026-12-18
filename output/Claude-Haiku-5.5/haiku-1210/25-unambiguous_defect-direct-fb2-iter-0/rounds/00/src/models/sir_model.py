"""Susceptible-Infectious-Recovered (SIR) model."""

import numpy as np

from models.base import (integrate_rk4, require_nonnegative,
                         require_positive, require_time_settings, to_float)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model with mass-action transmission beta*S*I/N.

    ``R0`` in the configuration is the initial number of recovered
    individuals. The basic reproduction number beta/gamma is stored in
    ``basic_reproduction_number``.
    """

    def __init__(self, config=None):
        cfg = dict(DEFAULT_CONFIG)
        if config is not None:
            cfg.update(config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        gamma = to_float("gamma", cfg["gamma"])
        if gamma <= 0:
            raise ValueError(
                "recovery rate gamma must be positive; a zero recovery "
                "rate leaves R0 undefined and is not supported")
        self.gamma = gamma
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0_init = require_nonnegative("R0", cfg["R0"])
        s0_value = cfg.get("S0")
        if s0_value is None:
            s0_value = self.N - self.I0 - self.R0_init
        self.S0 = require_nonnegative("S0", s0_value)
        if abs(self.S0 + self.I0 + self.R0_init - self.N) > 1e-6 * self.N:
            raise ValueError("S0 + I0 + R0 must equal N")
        self.days, self.dt = require_time_settings(cfg["days"], cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma

    def _derivative(self, t, y):
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections,
                         new_infections - recoveries,
                         recoveries])

    def run_simulation(self):
        """Integrate the model; returns arrays S, I and R."""
        traj = integrate_rk4(self._derivative,
                             [self.S0, self.I0, self.R0_init],
                             self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(),
                "R": traj[:, 2].copy()}
