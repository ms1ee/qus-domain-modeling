"""Susceptible-Infectious-Recovered (SIR) model.

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is R0 = beta / gamma.
"""

from __future__ import annotations

import logging

import numpy as np

from config import SIR_DEFAULTS
from models.base import (
    check_population_sum,
    merge_config,
    require_non_negative,
    require_positive,
    rk4_integrate,
    validate_time_settings,
)

logger = logging.getLogger(__name__)


class SIRModel:
    """Deterministic SIR model.

    Config keys: N, beta, gamma, S0, I0, R0 (initial recovered count), days, dt.
    Invalid parameters raise ValueError with a descriptive message.
    """

    def __init__(self, config=None):
        cfg = merge_config(SIR_DEFAULTS, config)
        self.model_name = "SIR"
        self.model_type = "deterministic compartmental"
        self.N = require_positive("population N", cfg["N"])
        self.beta = require_non_negative("transmission rate beta", cfg["beta"])
        self.gamma = require_positive("recovery rate gamma", cfg["gamma"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.R0 = require_non_negative("initial recovered R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0 - self.R0
        self.S0 = require_non_negative("S0", s0)
        check_population_sum(self.N, {"S": self.S0, "I": self.I0, "R": self.R0})
        self.simulation_days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        self.days = self.simulation_days
        self.basic_reproduction_number = self.beta / self.gamma

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR system."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            dict with "S", "I", "R" numpy arrays of length days + 1.
        """
        logger.info("Running SIR model for %d days (R0=%.3f)", self.days, self.basic_reproduction_number)
        trajectory = rk4_integrate(
            self._rhs, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        return {
            "S": trajectory[:, 0].copy(),
            "I": trajectory[:, 1].copy(),
            "R": trajectory[:, 2].copy(),
        }
