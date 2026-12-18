"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Equations: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.
A recovery rate gamma must be strictly positive: R0 = beta/gamma is undefined for
gamma = 0. For the no-recovery case use the SI model instead.
"""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np

from models.common import (check_compartments, check_count, check_dt,
                           check_non_negative, check_positive, rk4_integrate)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "I0": 1, "R0": 0,
    "days": 100, "dt": 0.1,
}


class SIRModel:
    """SIR epidemic model.

    The config key ``R0`` is the initial number of recovered individuals.
    The basic reproduction number is available through
    :meth:`basic_reproduction_number`.
    """

    def __init__(self, config: Optional[dict] = None) -> None:
        if config is not None and not isinstance(config, dict):
            raise ValueError(f"config must be a dictionary, got {type(config).__name__}")
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.config = cfg
        self.user_S0 = user["S0"] if "S0" in user else None
        self._validate_parameters(cfg)

    def _validate_parameters(self, cfg: dict) -> None:
        """Validate every parameter, in order: time, population, rates, initial state."""
        self.days = check_count("days", cfg["days"])
        self.dt = check_dt(cfg["dt"])
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        if self.gamma == 0:  # defensive; check_positive already rejects zero
            raise ValueError("gamma must be positive: R0 = beta/gamma is undefined for gamma=0")
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        S0 = self.user_S0 if self.user_S0 is not None else self.N - self.I0 - self.R0
        self.S0 = check_non_negative("S0", S0)
        check_compartments(self.N, {"S0": self.S0, "I0": self.I0, "R0": self.R0})

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta/gamma (gamma is always positive for a valid model)."""
        return self.beta / self.gamma

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        S, I, _ = y
        new_infections = self.beta * S * I / self.N
        return np.array([-new_infections,
                         new_infections - self.gamma * I,
                         self.gamma * I])

    def run_simulation(self) -> dict:
        """Return arrays "S", "I", "R" with one value per day from day 0 to ``days``."""
        # Re-validate every attribute in case it was modified after construction.
        self._validate_parameters({"days": self.days, "dt": self.dt, "N": self.N,
                                   "beta": self.beta, "gamma": self.gamma,
                                   "I0": self.I0, "R0": self.R0})
        out = rk4_integrate(self._rhs, [self.S0, self.I0, self.R0], self.days, self.dt)
        logger.info("SIR simulation finished: R0=%.3f", self.basic_reproduction_number())
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy(), "R": out[:, 2].copy()}
