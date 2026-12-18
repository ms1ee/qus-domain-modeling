"""Susceptible-Infectious (SI) model.

Equations: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N.
"""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np

from models.common import (check_compartments, check_count, check_dt,
                           check_non_negative, check_positive, rk4_integrate)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {"N": 10000, "beta": 0.01, "r": 10, "I0": 1, "days": 200, "dt": 1.0}


class SIModel:
    """SI epidemic model integrated with RK4."""

    def __init__(self, config: Optional[dict] = None) -> None:
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        S0 = user["S0"] if "S0" in user else self.N - self.I0
        self.S0 = check_non_negative("S0", S0)
        check_compartments(self.N, {"S0": self.S0, "I0": self.I0})
        self.days = check_count("days", cfg["days"])
        self.dt = check_dt(cfg["dt"])

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        S, I = y
        new_infections = self.beta * self.r * S * I / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Return arrays "S" and "I" with one value per day from day 0 to ``days``."""
        out = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        logger.info("SI simulation finished: %d days", self.days)
        return {"S": out[:, 0].copy(), "I": out[:, 1].copy()}
