"""Susceptible-Infectious (SI) epidemic model.

Dynamics:
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
integrated with a fourth-order Runge-Kutta scheme.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from .base import Model, merge_config, require_compartment_sum, require_positive, require_time_step
from .integrators import rk4_daily

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": None,  # None -> N - I0
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel(Model):
    """SI model with contact-rate driven transmission."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        super().__init__("SI", cfg["N"], cfg["days"])
        self.beta = require_positive("beta", cfg["beta"], allow_zero=True)
        self.r = require_positive("contact rate r", cfg["r"], allow_zero=True)
        self.I0 = require_positive("I0", cfg["I0"], allow_zero=True)
        if cfg["S0"] is None:
            self.S0 = self.N - self.I0
        else:
            self.S0 = require_positive("S0", cfg["S0"], allow_zero=True)
        self.dt = require_time_step(cfg["dt"])
        require_compartment_sum("SI initial conditions", self.N, {"S0": self.S0, "I0": self.I0})

    def _deriv(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Simulate the model; returns arrays S and I with one value per day (0..days)."""
        traj = rk4_daily(self._deriv, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
