"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Equations (discrete daily forward-Euler update, one step per dt):
    S_{t+1} = S_t - dt * beta * S * I / N
    E_{t+1} = E_t + dt * (beta * S * I / N - sigma * E)
    I_{t+1} = I_t + dt * (sigma * E - gamma * I)
    R_{t+1} = R_t + dt * gamma * I
"""

from __future__ import annotations

import logging

import numpy as np

from models.base import merge_config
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
    "dt": 1.0,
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

    def _integrate(self) -> np.ndarray:
        """Forward-Euler integration with step dt; one row stored per whole day."""
        steps_per_day = max(1, int(round(1.0 / self.dt)))
        h = self.dt if steps_per_day == 1 else 1.0 / steps_per_day
        y = np.array([self.S0, self.E0, self.I0, self.R0], dtype=float)
        out = np.empty((self.days + 1, 4), dtype=float)
        out[0] = y
        for day in range(1, self.days + 1):
            for _ in range(steps_per_day):
                y = y + h * self._derivative(y)
                y = np.maximum(y, 0.0)
            out[day] = y
        if not np.all(np.isfinite(out)):
            raise FloatingPointError("SEIR integration produced non-finite values")
        return out

    def run_simulation(self) -> dict:
        """Run the simulation and return daily arrays and the basic reproduction number."""
        traj = self._integrate()
        self.result = {
            "S": traj[:, 0].copy(),
            "E": traj[:, 1].copy(),
            "I": traj[:, 2].copy(),
            "R": traj[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number),
        }
        return self.result
