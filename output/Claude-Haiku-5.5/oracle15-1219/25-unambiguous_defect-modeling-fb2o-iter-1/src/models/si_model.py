"""Susceptible-Infectious (SI) model.

Equations (mass-action contacts):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""
from __future__ import annotations

import logging
from typing import Dict, Optional

import numpy as np

from models.base import (
    InfectiousDiseaseModel,
    merge_config,
    require_days,
    require_dt,
    require_non_negative,
    require_positive,
    rk4_integrate,
)
from settings import DEFAULT_CONFIG

logger = logging.getLogger(__name__)


class SIModel(InfectiousDiseaseModel):
    """SI epidemic model integrated with a fixed-step RK4 scheme."""

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG["si"], config)
        population = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.contact_rate = self.r
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        if abs(self.S0 + self.I0 - population) > 1e-6 * population:
            raise ValueError(
                f"S0 + I0 must equal N ({self.S0 + self.I0} != {population})"
            )
        self.N = population
        super().__init__("SI", population, self.days)

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        infection = self.beta * self.r * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation; returns arrays "S" and "I" with days+1 values."""
        y = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        logger.info("SI simulation finished: %d days", self.days)
        return {"S": y[:, 0].copy(), "I": y[:, 1].copy()}
