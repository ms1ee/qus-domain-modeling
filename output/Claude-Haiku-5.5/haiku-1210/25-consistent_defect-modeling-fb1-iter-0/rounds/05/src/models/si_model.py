"""Susceptible-Infectious (SI) model.

Equations (contact rate r, transmission rate beta, frequency-dependent force):
    dS/dt = -r * beta * S * I / N
    dI/dt =  r * beta * S * I / N
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.ode_solver import integrate_daily
from validation import raise_if_invalid, validate_model_config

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
    """SI epidemic model integrated with an RK4 scheme and reported daily."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        if config:
            cfg.update(config)
        raise_if_invalid(validate_model_config(
            cfg, rate_keys=("beta", "r"), compartment_keys=("S0", "I0")))
        self.config = cfg
        self.N = int(cfg["N"])
        self.beta = float(cfg["beta"])
        self.r = float(cfg["r"])
        self.S0 = float(cfg["S0"])
        self.I0 = float(cfg["I0"])
        self.days = int(cfg["days"])
        self.dt = float(cfg["dt"])

    def _rhs(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        infection = self.r * self.beta * s * i / self.N
        return np.array([-infection, infection])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Integrate from day 0 to day `days`; return daily S and I arrays."""
        traj = integrate_daily(self._rhs, [self.S0, self.I0], self.days, self.dt)
        return {"S": traj[:, 0].copy(), "I": traj[:, 1].copy()}
