"""Susceptible-Infectious (SI) model.

Equations (mass-action with contact rate r):
    dS/dt = -beta * r * S * I / N
    dI/dt =  beta * r * S * I / N
"""

from __future__ import annotations

import numpy as np

from validation import ensure_valid, validate_model_inputs
from .common import integrate_rk4, merge_config

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999,
    "I0": 1,
    "days": 200,
    "dt": 0.1,
}


class SIModel:
    """SI epidemic model simulated with fixed-step RK4 integration."""

    def __init__(self, config=None):
        """Create the model.

        Args:
            config: Optional mapping overriding ``DEFAULT_CONFIG``. Keys:
                N, beta, r, S0, I0, days, dt.

        Raises:
            ValueError: If any parameter is invalid.
        """
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = cfg["N"]
        self.beta = cfg["beta"]
        self.r = cfg["r"]
        self.S0 = cfg["S0"]
        self.I0 = cfg["I0"]
        self.days = cfg["days"]
        self.dt = cfg["dt"]
        ensure_valid(validate_model_inputs(
            "SI", self.N,
            {"beta": self.beta, "r": self.r},
            {"S0": self.S0, "I0": self.I0},
            self.days, self.dt,
        ))

    def _deriv(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = y
        new_infections = self.beta * self.r * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Run the simulation.

        Returns:
            Dictionary with ``"S"``, ``"I"`` (arrays of length days+1) and
            ``"time"`` (day index array).
        """
        data = integrate_rk4(self._deriv, [self.S0, self.I0], self.days, self.dt)
        return {
            "time": np.arange(int(self.days) + 1, dtype=float),
            "S": data[:, 0],
            "I": data[:, 1],
        }
