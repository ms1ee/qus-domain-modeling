"""Susceptible-Infectious (SI) model.

Equations (contact rate r, transmission rate beta, total population N):

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

import logging

import numpy as np

from config import SI_DEFAULTS
from models.base import (
    check_population_sum,
    merge_config,
    require_non_negative,
    require_positive,
    rk4_integrate,
    validate_time_settings,
)

logger = logging.getLogger(__name__)


class SIModel:
    """Deterministic SI model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config=None):
        cfg = merge_config(SI_DEFAULTS, config)
        self.model_name = "SI"
        self.model_type = "deterministic compartmental"
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("transmission rate beta", cfg["beta"])
        self.r = require_non_negative("contact rate r", cfg["r"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0
        self.S0 = require_non_negative("S0", s0)
        check_population_sum(self.N, {"S": self.S0, "I": self.I0})
        self.simulation_days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])
        self.days = self.simulation_days

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI system."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            dict with "S" and "I" numpy arrays of length days + 1 (day 0 .. days).
        """
        logger.info("Running SI model for %d days", self.days)
        trajectory = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
