"""Susceptible-Infectious-Recovered (SIR) model.

Equations:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
Basic reproduction number: R0 = beta / gamma.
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


class SIRModel(InfectiousDiseaseModel):
    """SIR epidemic model with RK4 integration.

    Invalid parameters (negative beta, zero or negative gamma, inconsistent
    initial counts) raise ValueError so that callers can handle them.
    """

    def __init__(self, config: Optional[dict] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG["sir"], config)
        population = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        # R0 in the config is the initial number of recovered individuals.
        self.initial_recovered = require_non_negative("R0", cfg["R0"])
        s0_value = cfg["S0"] if cfg["S0"] is not None else population - self.I0 - self.initial_recovered
        self.S0 = require_non_negative("S0", s0_value)
        if abs(self.S0 + self.I0 + self.initial_recovered - population) > 1e-6 * population:
            raise ValueError("S0 + I0 + R0 must equal N")
        self.days = require_days(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        self.N = population
        self.basic_reproduction_number = self.beta / self.gamma
        super().__init__("SIR", population, self.days)

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _r = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation; returns arrays "S", "I", "R" with days+1 values."""
        y = rk4_integrate(
            self._rhs, [self.S0, self.I0, self.initial_recovered], self.days, self.dt
        )
        logger.info("SIR simulation finished: R0 = %.3f", self.basic_reproduction_number)
        return {"S": y[:, 0].copy(), "I": y[:, 1].copy(), "R": y[:, 2].copy()}
