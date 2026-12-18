"""Susceptible-Infectious-Recovered (SIR) model.

Equations (continuous time, integrated with explicit Euler):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma.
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
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model. The config key ``R0`` is the initial number of recovered individuals."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.initial_recovered = require_non_negative("R0", cfg["R0"])
        if cfg["S0"] is None:
            s0_value = self.N - self.I0 - self.initial_recovered
        else:
            s0_value = cfg["S0"]
        self.S0 = require_non_negative("S0", s0_value)
        require_population_sum(
            self.N,
            {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered},
        )
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        self.basic_reproduction_number = self.beta / self.gamma
        self.result = None

    def _derivative(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        S, I, _R = y
        new_infections = self.beta * S * I / self.N
        recoveries = self.gamma * I
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> dict:
        """Run the simulation and return daily arrays for S, I and R."""
        y0 = np.array([self.S0, self.I0, self.initial_recovered], dtype=float)
        traj = integrate_euler(self._derivative, y0, self.days, self.dt)
        self.result = {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
        return self.result
