"""Susceptible-Infectious (SI) model.

Equations (per day):
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import numpy as np

from .ode_utils import check_float, integrate_daily, validate_time_settings

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.01,
    "r": 10,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 1.0,
}


class SIModel:
    """Susceptible-Infectious model without recovery."""

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = check_float("N", cfg["N"], minimum=0.0, strict_min=True)
        self.beta = check_float("beta", cfg["beta"], minimum=0.0)
        self.r = check_float("r", cfg["r"], minimum=0.0)
        self.S0 = check_float("S0", cfg["S0"], minimum=0.0)
        self.I0 = check_float("I0", cfg["I0"], minimum=0.0)
        if self.S0 + self.I0 > self.N * (1.0 + 1e-9):
            raise ValueError("S0 + I0 must not exceed N")
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])

    def _derivatives(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        susceptible, infected = y
        new_infections = self.beta * self.r * susceptible * infected / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation.

        Returns:
            dict with keys "S" and "I": arrays with one value per day (day 0..days).
        """
        states = integrate_daily(self._derivatives, [self.S0, self.I0], self.days, self.dt)
        logger.info("SI simulation finished: %d days", self.days)
        return {"S": states[:, 0].copy(), "I": states[:, 1].copy()}
