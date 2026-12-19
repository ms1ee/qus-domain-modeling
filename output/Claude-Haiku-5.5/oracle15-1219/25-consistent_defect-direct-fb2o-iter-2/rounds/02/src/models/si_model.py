"""Susceptible-Infectious (SI) model."""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.common import (integrate_daily, merge_config, require_nonnegative,
                           require_positive, validate_population,
                           validate_time_settings)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000, "beta": 0.01, "r": 10, "S0": None, "I0": 1,
    "days": 200, "dt": 0.1,
}


class SIModel:
    """SI model: dS/dt = -beta*r*S*I/N, dI/dt = beta*r*S*I/N."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.r = require_nonnegative("r", cfg["r"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0
        self.S0 = require_nonnegative("S0", s0)
        self.days, self.dt, _ = validate_time_settings(cfg["days"], cfg["dt"])
        validate_population(self.N, {"S0": self.S0, "I0": self.I0})
        self.result: Optional[Dict[str, np.ndarray]] = None

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        infection = self.beta * self.r * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Simulate and return daily arrays ``S`` and ``I`` (days 0..days)."""
        y = integrate_daily(self._rhs, [self.S0, self.I0], self.days, self.dt)
        self.result = {"S": y[:, 0].copy(), "I": y[:, 1].copy()}
        return self.result
