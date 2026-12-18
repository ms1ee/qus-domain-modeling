"""Susceptible-Infectious-Recovered (SIR) epidemic model.

Dynamics:
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
The basic reproduction number is R0 = beta / gamma.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from .base import Model, merge_config, require_compartment_sum, require_positive, require_time_step
from .integrators import rk4_daily

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,  # None -> N - I0 - R0
    "I0": 1,
    "R0": 0,  # initial number of recovered individuals
    "days": 100,
    "dt": 0.1,
}


class SIRModel(Model):
    """SIR model with mass-action transmission."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = merge_config(DEFAULT_CONFIG, config)
        super().__init__("SIR", cfg["N"], cfg["days"])
        self.beta = require_positive("beta", cfg["beta"], allow_zero=True)
        self.gamma = require_positive("gamma", cfg["gamma"])
        self.I0 = require_positive("I0", cfg["I0"], allow_zero=True)
        self.R0 = require_positive("R0 (initial recovered)", cfg["R0"], allow_zero=True)
        if cfg["S0"] is None:
            self.S0 = self.N - self.I0 - self.R0
        else:
            self.S0 = require_positive("S0", cfg["S0"], allow_zero=True)
        self.dt = require_time_step(cfg["dt"])
        require_compartment_sum(
            "SIR initial conditions",
            self.N,
            {"S0": self.S0, "I0": self.I0, "R0": self.R0},
        )
        self.basic_reproduction_number = self.beta / self.gamma

    def _deriv(self, t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _ = y
        new_infections = self.beta * s * i / self.N
        return np.array([-new_infections, new_infections - self.gamma * i, self.gamma * i])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Simulate the model; returns arrays S, I, R with one value per day (0..days)."""
        traj = rk4_daily(self._deriv, [self.S0, self.I0, self.R0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy(), "R": traj[:, 2].copy()}
