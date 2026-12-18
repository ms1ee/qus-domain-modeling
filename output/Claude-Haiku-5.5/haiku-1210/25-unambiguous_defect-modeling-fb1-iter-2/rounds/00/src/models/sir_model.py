"""Deterministic SIR (Susceptible-Infectious-Recovered) model."""

from __future__ import annotations

import logging
from typing import Dict, Optional

import numpy as np

from models.common import integrate_fixed_step
from validation import (
    require_non_negative,
    require_population_split,
    require_positive,
    require_time_settings,
)

LOGGER = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000.0,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999.0,
    "I0": 1.0,
    "R0": 0.0,
    "days": 100,
    "dt": 0.1,
}


class SIRModel:
    """SIR model. The config key R0 is the *initial recovered count*.

    The basic reproduction number beta/gamma is exposed as the property
    ``basic_reproduction_number``. A zero recovery rate is accepted (no
    recovery; R0 becomes infinite) and logged, while negative rates raise
    ValueError.
    """

    def __init__(self, config: Optional[Dict] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.gamma = require_non_negative("gamma", cfg["gamma"])
        split = require_population_split(
            self.N, {"S0": cfg["S0"], "I0": cfg["I0"], "R0": cfg["R0"]}
        )
        self.S0 = split["S0"]
        self.I0 = split["I0"]
        self.R0_initial = split["R0"]
        self.days, self.dt = require_time_settings(cfg["days"], cfg["dt"])
        if self.gamma == 0:
            LOGGER.warning("Recovery rate gamma = 0: no recovery, R0 is infinite")
        self.result: Optional[Dict[str, np.ndarray]] = None

    @property
    def basic_reproduction_number(self) -> float:
        """Basic reproduction number R0 = beta / gamma (inf if gamma == 0)."""
        if self.gamma == 0:
            return float("inf")
        return self.beta / self.gamma

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation; returns S, I, R arrays with days + 1 entries."""
        traj = integrate_fixed_step(
            self._rhs, [self.S0, self.I0, self.R0_initial], self.days, self.dt
        )
        self.result = {
            "S": traj[:, 0].copy(),
            "I": traj[:, 1].copy(),
            "R": traj[:, 2].copy(),
        }
        return dict(self.result)
