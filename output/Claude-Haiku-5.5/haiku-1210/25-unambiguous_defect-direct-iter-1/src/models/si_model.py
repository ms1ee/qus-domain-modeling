"""Susceptible-Infectious (SI) epidemic model.

Equations:
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

import numpy as np

from models.base import (merge_config, rk4_integrate, require_days_compat,
                         require_dt, require_non_negative, require_positive)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """Deterministic SI model integrated with RK4."""

    def __init__(self, config: Optional[Mapping[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = require_positive("N", cfg["N"])
        self.beta = require_non_negative("beta", cfg["beta"])
        self.r = require_non_negative("r", cfg["r"])
        self.S0 = require_non_negative("S0", cfg["S0"])
        self.I0 = require_non_negative("I0", cfg["I0"])
        self.days = require_days_compat(cfg["days"])
        self.dt = require_dt(cfg["dt"])
        if self.S0 + self.I0 > self.N + 1e-9:
            raise ValueError("S0 + I0 must not exceed N")

    def _rhs(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        susceptible, infectious = y
        new_infections = self.beta * self.r * susceptible * infectious / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation; arrays hold one value per day from day 0 to ``days``."""
        traj = rk4_integrate(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0], "I": traj[:, 1]}
