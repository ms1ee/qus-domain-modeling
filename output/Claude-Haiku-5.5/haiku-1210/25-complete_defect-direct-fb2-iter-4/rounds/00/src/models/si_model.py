"""Susceptible-Infectious (SI) model.

Equations (continuous time, integrated with explicit Euler):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

import logging

import numpy as np

from models.base import integrate_euler, merge_config
from validation import (
    require_non_negative,
    require_population_sum,
    require_positive,
    require_positive_int,
)

logger = logging.getLogger(__name__)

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
    """Susceptible-Infectious model with daily output."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        require_population_sum(self.N, {"S0": self.S0, "I0": self.I0})
        self.result = None

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation and return daily arrays for S and I."""
        y0 = np.array([self.S0, self.I0], dtype=float)
        traj = integrate_euler(self._derivative, y0, self.days, self.dt)
        self.result = {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
        return self.result
