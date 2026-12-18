"""Susceptible-Infectious-Recovered (SIR) model (PRD 2.1).

    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I

The basic reproduction number is reported as R0 = beta / gamma (PRD definition).
gamma = 0 is a valid edge case: the recovery term vanishes and the model
reduces to the SI model; R0 is then reported as +inf (no division by zero).
"""
from __future__ import annotations

import logging

import numpy as np

from config import SIR_DEFAULTS
from models.integrator import integrate_daily, safe_ratio
from validation import ParameterValidator, ValidationError

logger = logging.getLogger(__name__)

REQUIRED_KEYS = ("N", "beta", "gamma", "I0", "R0", "days", "dt")


class SIRModel:
    """SIR epidemic model with parameter validation and edge-case handling."""

    def __init__(self, config=None):
        if config is not None and not isinstance(config, dict):
            raise ValidationError("CONFIG_TYPE", "config must be a dict or None")
        user_cfg = dict(config or {})
        cfg = {**SIR_DEFAULTS, **user_cfg}
        if user_cfg.get("S0") is None:
            # S0 not given explicitly: derive it so that S0 + I0 + R0 = N.
            cfg["S0"] = None
        validator = ParameterValidator("SIR")
        validator.check_missing(cfg, REQUIRED_KEYS)
        self.config = cfg
        self.N = validator.check_population(cfg["N"])
        self.beta = validator.check_non_negative("beta", cfg["beta"])
        self.gamma = validator.check_non_negative("gamma", cfg["gamma"])
        self.I0 = validator.check_non_negative("I0", cfg["I0"])
        # Config key R0 is the initial number of recovered individuals.
        self.initial_recovered = validator.check_non_negative("R0", cfg["R0"])
        s0 = cfg.get("S0")
        if s0 is None:
            s0 = self.N - self.I0 - self.initial_recovered
        self.S0 = validator.check_non_negative("S0", s0)
        self.days = validator.check_days(cfg["days"])
        self.dt = validator.check_dt(cfg["dt"])
        validator.check_initial_conditions(
            self.N, {"S0": self.S0, "I0": self.I0, "R0": self.initial_recovered})

        if self.gamma == 0:
            logger.warning("gamma = 0: recovery is disabled, SIR reduces to the SI model "
                           "and the basic reproduction number is infinite")
        # Division-safe basic reproduction number R0 = beta / gamma.
        self.basic_reproduction_number = safe_ratio(self.beta, self.gamma)

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        return np.array([-new_infections,
                         new_infections - self.gamma * I,
                         self.gamma * I])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns a dict with arrays "S", "I", "R" (one value per day, day 0..days).
        """
        y0 = np.array([self.S0, self.I0, self.initial_recovered], dtype=float)
        trajectory = integrate_daily(self._rhs, y0, self.days, self.dt)
        return {"S": trajectory[:, 0], "I": trajectory[:, 1], "R": trajectory[:, 2]}
