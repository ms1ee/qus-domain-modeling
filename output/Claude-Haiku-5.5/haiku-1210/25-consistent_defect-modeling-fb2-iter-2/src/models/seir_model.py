"""Susceptible-Exposed-Infectious-Recovered (SEIR) model (PRD 2.1).

    lambda = beta * r * (I + k * E) / N     (k = latent_infectiousness, default 0)
    dS/dt = -lambda * S
    dE/dt =  lambda * S - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

k = 0 means exposed individuals are not infectious (standard SEIR). k > 0
allows transmission during the incubation period (used for the latent-period
comparison, PRD 2.5).
"""
from __future__ import annotations

import logging

import numpy as np

from config import SEIR_DEFAULTS
from models.integrator import integrate_daily, safe_ratio
from validation import ParameterValidator, ValidationError

logger = logging.getLogger(__name__)

REQUIRED_KEYS = ("N", "beta", "sigma", "gamma", "r", "E0", "I0", "R0", "days", "dt")


class SEIRModel:
    """SEIR epidemic model."""

    def __init__(self, config=None):
        if config is not None and not isinstance(config, dict):
            raise ValidationError("CONFIG_TYPE", "config must be a dict or None")
        cfg = {**SEIR_DEFAULTS, **(config or {})}
        validator = ParameterValidator("SEIR")
        validator.check_missing(cfg, ("N", "beta", "sigma", "gamma", "r", "E0", "I0", "R0",
                                      "days", "dt"))
        self.N = validator.check_population(cfg["N"])
        self.beta = validator.check_non_negative("beta", cfg["beta"])
        self.sigma = validator.check_non_negative("sigma", cfg["sigma"])
        self.gamma = validator.check_non_negative("gamma", cfg["gamma"])
        self.r = validator.check_non_negative("r", cfg["r"])
        self.latent_infectiousness = validator.check_non_negative(
            "latent_infectiousness", cfg.get("latent_infectiousness", 0.0))
        self.E0 = validator.check_non_negative("E0", cfg["E0"])
        self.I0 = validator.check_non_negative("I0", cfg["I0"])
        self.initial_recovered = validator.check_non_negative("R0", cfg["R0"])
        s0 = cfg.get("S0")
        if s0 is None:
            # PRD default: S0 = N - E0 - I0 - R0 (i.e. N-1 with E0=0, I0=1, R0=0).
            s0 = self.N - self.E0 - self.I0 - self.initial_recovered
        self.S0 = validator.check_non_negative("S0", s0)
        self.days = validator.check_days(cfg["days"])
        self.dt = validator.check_dt(cfg["dt"])
        validator.check_initial_conditions(self.N, {
            "S0": self.S0, "E0": self.E0, "I0": self.I0, "R0": self.initial_recovered})
        self.config = cfg
        # Basic reproduction number of the SEIR model: beta * r / gamma.
        self.R0_basic = safe_ratio(self.beta * self.r, self.gamma)
        if self.gamma == 0:
            logger.warning("gamma = 0: no recovery in SEIR; R0_basic is infinite")

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        force = self.beta * self.r * (I + self.latent_infectiousness * E) / self.N
        new_exposed = force * S
        return np.array([-new_exposed,
                         new_exposed - self.sigma * E,
                         self.sigma * E - self.gamma * I,
                         self.gamma * I])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns arrays "S", "E", "I", "R", "time" (day 0..days) and the float
        "R0_basic".
        """
        y0 = np.array([self.S0, self.E0, self.I0, self.initial_recovered], dtype=float)
        trajectory = integrate_daily(self._rhs, y0, self.days, self.dt)
        return {
            "S": trajectory[:, 0],
            "E": trajectory[:, 1],
            "I": trajectory[:, 2],
            "R": trajectory[:, 3],
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.R0_basic),
        }
