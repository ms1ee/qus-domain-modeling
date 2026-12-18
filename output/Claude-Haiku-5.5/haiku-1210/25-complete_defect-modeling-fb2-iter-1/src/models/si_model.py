"""SI (Susceptible-Infectious) model (PRD 2.1)."""

from __future__ import annotations

import logging

import numpy as np

from models.base import Model, check_non_negative, check_positive

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000.0,
    "beta": 0.01,
    "r": 10.0,
    "S0": 9999.0,
    "I0": 1.0,
    "days": 200,
    "dt": 1.0,
}


class SIModel(Model):
    """SI model: dS/dt = -r*beta*S*I/N and dI/dt = r*beta*S*I/N."""

    def __init__(self, config=None) -> None:
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)
        super().__init__("SI", cfg["days"], cfg["dt"])
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.r = check_non_negative("r", cfg["r"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        if abs(self.S0 + self.I0 - self.N) > 1e-6 * self.N:
            raise ValueError(
                f"S0 + I0 must equal N ({self.N}), got {self.S0 + self.I0}"
            )

    def _rhs(self, state: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI equations."""
        s, i = state
        new_infections = self.r * self.beta * s * i / self.N
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> dict:
        """Simulate the model.

        Returns:
            dict with keys "S" and "I": arrays with one value per day (day 0..days).
        """
        logger.info("Running SI model for %d days", self.simulation_days)
        history = self.integrate(self._rhs, [self.S0, self.I0])
        return {"S": history[:, 0].copy(), "I": history[:, 1].copy()}
