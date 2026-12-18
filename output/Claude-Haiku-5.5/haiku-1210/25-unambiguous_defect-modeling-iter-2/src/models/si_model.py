"""Susceptible-Infectious (SI) model.

Equations:
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.numerics import rk4_integrate
from validation import require_non_negative, require_positive, require_positive_int

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """SI epidemic model integrated with a fourth-order Runge-Kutta scheme."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        self.N = require_positive_int("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.days = require_positive_int("days", cfg["days"])
        self.dt = require_positive("dt", cfg["dt"])
        if self.S0 + self.I0 > self.N:
            raise ValueError(
                f"S0 + I0 ({self.S0 + self.I0}) must not exceed N ({self.N})"
            )

    def _deriv(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate the model and return daily S and I arrays (days 0..days)."""
        trajectory = rk4_integrate(self._deriv, [self.S0, self.I0], self.days, self.dt)
        return {"S": trajectory[:, 0], "I": trajectory[:, 1]}
