"""Susceptible-Infectious-Recovered (SIR) model.

Equations (per day):
    dS/dt = -beta * S * I / N
    dI/dt =  beta * S * I / N - gamma * I
    dR/dt =  gamma * I
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import numpy as np

from .ode_utils import check_float, integrate_daily, validate_time_settings

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "N": 10000,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": None,
    "I0": 1,
    "R0": 0,
    "days": 100,
    "dt": 1.0,
}


class SIRModel:
    """SIR model.

    Attributes:
        N: total population.
        beta: transmission rate.
        gamma: recovery rate.
        R0: initial number of recovered individuals (config key "R0").
        R0_basic: basic reproduction number beta / gamma.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.N = check_float("N", cfg["N"], minimum=0.0, strict_min=True)
        # Negative transmission rates are rejected explicitly.
        self.beta = check_float("beta", cfg["beta"], minimum=0.0)
        # A zero recovery rate makes beta / gamma undefined, so it is rejected.
        self.gamma = check_float("gamma", cfg["gamma"], minimum=0.0, strict_min=True)
        self.I0 = check_float("I0", cfg["I0"], minimum=0.0)
        self.R0 = check_float("R0", cfg["R0"], minimum=0.0)
        if cfg["S0"] is None:
            self.S0 = self.N - self.I0 - self.R0
        else:
            self.S0 = check_float("S0", cfg["S0"], minimum=0.0)
        if self.S0 < 0.0 or self.S0 + self.I0 + self.R0 > self.N * (1.0 + 1e-9):
            raise ValueError("S0 + I0 + R0 must not exceed N and all must be non-negative")
        self.R0_basic = self.beta / self.gamma
        self.days, self.dt = validate_time_settings(cfg["days"], cfg["dt"])

    def _derivatives(self, _t: float, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        susceptible, infected, _recovered = y
        new_infections = self.beta * susceptible * infected / self.N
        recoveries = self.gamma * infected
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Run the simulation.

        Returns:
            dict with keys "S", "I", "R": arrays with one value per day (day 0..days).
        """
        states = integrate_daily(
            self._derivatives, [self.S0, self.I0, self.R0], self.days, self.dt
        )
        logger.info("SIR simulation finished: R0=%.3f", self.R0_basic)
        return {
            "S": states[:, 0].copy(),
            "I": states[:, 1].copy(),
            "R": states[:, 2].copy(),
        }
