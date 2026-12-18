"""Susceptible-Infectious (SI) model (PRD 2.1).

    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""
from __future__ import annotations

import numpy as np

from config import SI_DEFAULTS
from models.integrator import integrate_daily
from validation import ParameterValidator, ValidationError

REQUIRED_KEYS = ("N", "beta", "r", "S0", "I0", "days", "dt")


class SIModel:
    """SI epidemic model integrated with RK4."""

    def __init__(self, config=None):
        if config is not None and not isinstance(config, dict):
            raise ValidationError("CONFIG_TYPE", "config must be a dict or None")
        cfg = {**SI_DEFAULTS, **(config or {})}
        validator = ParameterValidator("SI")
        validator.check_missing(cfg, REQUIRED_KEYS)
        self.config = cfg
        self.N = validator.check_population(cfg["N"])
        self.beta = validator.check_non_negative("beta", cfg["beta"])
        self.r = validator.check_non_negative("r", cfg["r"])
        self.S0 = validator.check_non_negative("S0", cfg["S0"])
        self.I0 = validator.check_non_negative("I0", cfg["I0"])
        self.days = validator.check_days(cfg["days"])
        self.dt = validator.check_dt(cfg["dt"])
        validator.check_initial_conditions(self.N, {"S0": self.S0, "I0": self.I0})

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        S, I = y
        infections = self.beta * self.r * S * I / self.N
        return np.array([-infections, infections])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns a dict with arrays "S" and "I" (one value per day, day 0..days).
        """
        y0 = np.array([self.S0, self.I0], dtype=float)
        trajectory = integrate_daily(self._rhs, y0, self.days, self.dt)
        return {"S": trajectory[:, 0], "I": trajectory[:, 1]}
