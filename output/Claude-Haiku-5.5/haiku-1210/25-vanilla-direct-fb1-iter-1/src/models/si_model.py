"""Susceptible-Infectious (SI) model."""

from __future__ import annotations

import numpy as np

from models.base import (check_initial_conditions, integrate_rk4, merge_config,
                         require_nonnegative, require_positive, validate_time_parameters)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.01, "r": 10, "S0": 9999, "I0": 1, "days": 200, "dt": 1,
}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.config = cfg
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.r = require_nonnegative("r", cfg["r"])
        self.S0 = require_nonnegative("S0", cfg["S0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.days, self.dt = validate_time_parameters(cfg["days"], cfg["dt"])
        check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation; returns arrays S, I (one value per day, day 0..days)."""
        traj = integrate_rk4(self._rhs, np.array([self.S0, self.I0], dtype=float),
                             self.days, self.dt)
        return {
            "time": np.arange(self.days + 1, dtype=float),
            "S": traj[:, 0],
            "I": traj[:, 1],
        }
