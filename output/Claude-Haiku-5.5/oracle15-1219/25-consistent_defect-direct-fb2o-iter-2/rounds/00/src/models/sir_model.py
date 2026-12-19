"""Susceptible-Infectious-Recovered (SIR) model with parameter validation.

Note: the configuration key ``R0`` denotes the *initial number of recovered
individuals* (as required by the interface). The basic reproduction number is
exposed through :meth:`SIRModel.basic_reproduction_number`.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Optional

import numpy as np

from models.common import (integrate_daily, merge_config, require_nonnegative,
                           require_positive, require_rate,
                           validate_population, validate_time_settings)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": None, "I0": 1, "R0": 0,
    "days": 100, "dt": 0.1,
}


class SIRModel:
    """SIR model: dS = -beta*S*I/N, dI = beta*S*I/N - gamma*I, dR = gamma*I.

    ``gamma = 0`` is valid and reduces the model to the SI dynamics.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.gamma = require_rate("gamma", cfg["gamma"], upper=1.0)
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0 = require_nonnegative("R0", cfg["R0"])
        s0 = cfg["S0"] if cfg["S0"] is not None else self.N - self.I0 - self.R0
        self.S0 = require_nonnegative("S0", s0)
        self.days, self.dt, _ = validate_time_settings(cfg["days"], cfg["dt"])
        validate_population(self.N, {"S0": self.S0, "I0": self.I0,
                                     "R0": self.R0})
        self.result: Optional[Dict[str, np.ndarray]] = None

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta/gamma, or +inf when gamma == 0 (no recovery)."""
        if self.gamma == 0.0:
            return math.inf
        return self.beta / self.gamma

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        infection = self.beta * s * i / self.N
        recovery = self.gamma * i
        return np.array([-infection, infection - recovery, recovery])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Simulate and return daily arrays ``S``, ``I`` and ``R``."""
        y = integrate_daily(self._rhs, [self.S0, self.I0, self.R0],
                            self.days, self.dt)
        self.result = {"S": y[:, 0].copy(), "I": y[:, 1].copy(),
                       "R": y[:, 2].copy()}
        return self.result
