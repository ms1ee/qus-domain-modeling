"""Deterministic SI (Susceptible-Infectious) model.

New infections per day: beta * r * S * I / N. The population is closed,
so S + I = N at all times.
"""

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
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999.0,
    "I0": 1.0,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI epidemic model with configurable population, rates and horizon."""

    def __init__(self, config: Optional[Dict] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        split = require_population_split(self.N, {"S0": cfg["S0"], "I0": cfg["I0"]})
        self.S0 = split["S0"]
        self.I0 = split["I0"]
        self.days, self.dt = require_time_settings(cfg["days"], cfg["dt"])
        self.result: Optional[Dict[str, np.ndarray]] = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation; returns arrays S and I with days + 1 entries."""
        traj = integrate_fixed_step(self._rhs, [self.S0, self.I0], self.days, self.dt)
        self.result = {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
        return dict(self.result)
