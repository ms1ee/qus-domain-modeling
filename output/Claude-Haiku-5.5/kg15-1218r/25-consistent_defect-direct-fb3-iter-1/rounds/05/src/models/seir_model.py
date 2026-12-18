"""Susceptible-Exposed-Infectious-Recovered (SEIR) model.

Effective contact rate is beta*r. Optionally exposed individuals contribute to
transmission with weight ``E_infectivity`` (0 = not infectious during incubation).
"""

from __future__ import annotations

import logging
import math
from typing import Optional

import numpy as np

from models.common import (check_compartments, check_count, check_dt,
                           check_in_range, check_non_negative, check_positive,
                           rk4_integrate)

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20,
    "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 0.1, "E_infectivity": 0.0,
}


class SEIRModel:
    """SEIR epidemic model integrated with RK4."""

    def __init__(self, config: Optional[dict] = None) -> None:
        user = dict(config or {})
        cfg = {**DEFAULT_CONFIG, **user}
        self.config = cfg
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.sigma = check_non_negative("sigma", cfg["sigma"])
        self.gamma = check_non_negative("gamma", cfg["gamma"])
        self.r = check_non_negative("r", cfg["r"])
        self.E_infectivity = check_in_range("E_infectivity", cfg["E_infectivity"], 0.0, 1.0)
        self.E0 = check_non_negative("E0", cfg["E0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.R0 = check_non_negative("R0", cfg["R0"])
        S0 = user["S0"] if "S0" in user else self.N - self.E0 - self.I0 - self.R0
        self.S0 = check_non_negative("S0", S0)
        check_compartments(self.N, {"S0": self.S0, "E0": self.E0,
                                    "I0": self.I0, "R0": self.R0})
        self.days = check_count("days", cfg["days"])
        self.dt = check_dt(cfg["dt"])

    def basic_reproduction_number(self) -> float:
        """Return R0 = beta*r/gamma (infinite if gamma = 0)."""
        if self.gamma == 0:
            return math.inf
        return self.beta * self.r / self.gamma

    def _rhs(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SEIR equations."""
        S, E, I, _ = y
        new_infections = self.beta * self.r * S * (I + self.E_infectivity * E) / self.N
        return np.array([
            -new_infections,
            new_infections - self.sigma * E,
            self.sigma * E - self.gamma * I,
            self.gamma * I,
        ])

    def run_simulation(self) -> dict:
        """Return arrays S, E, I, R, time (day 0..days) and the float "R0_basic"."""
        out = rk4_integrate(self._rhs, [self.S0, self.E0, self.I0, self.R0],
                            self.days, self.dt)
        logger.info("SEIR simulation finished: R0=%.3f", self.basic_reproduction_number())
        return {
            "S": out[:, 0].copy(),
            "E": out[:, 1].copy(),
            "I": out[:, 2].copy(),
            "R": out[:, 3].copy(),
            "time": np.arange(self.days + 1, dtype=float),
            "R0_basic": float(self.basic_reproduction_number()),
        }
