"""Susceptible-Exposed-Infectious-Recovered (SEIR) model."""

from __future__ import annotations

import math
from typing import Any, Dict, Optional

import numpy as np

from models.common import (integrate_daily, merge_config, require_nonnegative,
                           require_positive, require_rate,
                           validate_population, validate_time_settings)

# PRD parameters. S0 = None means S0 = N - E0 - I0 - R0 (i.e. N-1 here).
DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "S0": None, "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1,
    "latent_infectiousness": 0.0,
}


class SEIRModel:
    """SEIR model with contact rate ``r``.

    Force of infection: beta*r*S*(I + k*E)/N, where ``k`` is the
    ``latent_infectiousness`` factor (0 = exposed individuals not infectious,
    which is the standard model).
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_nonnegative("beta", cfg["beta"])
        self.sigma = require_nonnegative("sigma", cfg["sigma"])
        self.gamma = require_nonnegative("gamma", cfg["gamma"])
        self.r = require_nonnegative("r", cfg["r"])
        self.latent_infectiousness = require_rate(
            "latent_infectiousness", cfg["latent_infectiousness"], upper=1.0)
        self.E0 = require_nonnegative("E0", cfg["E0"])
        self.I0 = require_nonnegative("I0", cfg["I0"])
        self.R0 = require_nonnegative("R0", cfg["R0"])
        s0 = (cfg["S0"] if cfg["S0"] is not None
              else self.N - self.E0 - self.I0 - self.R0)
        self.S0 = require_nonnegative("S0", s0)
        self.days, self.dt, _ = validate_time_settings(cfg["days"], cfg["dt"])
        validate_population(self.N, {"S0": self.S0, "E0": self.E0,
                                     "I0": self.I0, "R0": self.R0})
        self.result: Optional[Dict[str, np.ndarray]] = None

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta*r/gamma, or +inf when gamma == 0."""
        if self.gamma == 0.0:
            return math.inf
        return self.beta * self.r / self.gamma

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        s, e, i, _ = y
        force = (self.beta * self.r * s
                 * (i + self.latent_infectiousness * e) / self.N)
        becoming_infectious = self.sigma * e
        recovery = self.gamma * i
        return np.array([-force,
                         force - becoming_infectious,
                         becoming_infectious - recovery,
                         recovery])

    def run_simulation(self) -> Dict[str, Any]:
        """Simulate and return daily arrays S, E, I, R, time and R0_basic."""
        y = integrate_daily(self._rhs, [self.S0, self.E0, self.I0, self.R0],
                            self.days, self.dt)
        self.result = {
            "S": y[:, 0].copy(),
            "E": y[:, 1].copy(),
            "I": y[:, 2].copy(),
            "R": y[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": self.basic_reproduction_number(),
        }
        return self.result
