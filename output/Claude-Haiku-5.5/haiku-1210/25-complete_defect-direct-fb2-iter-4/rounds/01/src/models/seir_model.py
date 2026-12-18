"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (continuous time, integrated with explicit Euler):
    dS/dt = -beta * S * I / N
    dE/dt =  beta * S * I / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I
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
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "S0": None,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "days": 160,
    "dt": 0.1,
}


class SEIRModel:
    """SEIR model with daily output. With ``config=None`` the PRD values are used."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.sigma = require_positive("sigma", cfg["sigma"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.E0 = require_non_negative("E0", cfg["E0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            s0_value = self.N - self.E0 - self.I0 - self.R0
        else:
            s0_value = cfg["S0"]
        self.S0 = require_non_negative("S0", s0_value)
        require_population_sum(
            self.N,
            {"S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.R0},
        )
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma
        self.result = None

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        S, E, I, _R = y
        new_infections = self.beta * S * I / self.N
        return np.array(
            [
                -new_infections,
                new_infections - self.sigma * E,
                self.sigma * E - self.gamma * I,
                self.gamma * I,
            ]
        )

    def run_simulation(self) -> dict:
        """Run the simulation and return daily arrays and the basic reproduction number."""
        y0 = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        traj = integrate_euler(self._derivative, y0, self.days, self.dt)
        self.result = {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
        return self.result
