"""SIR (Susceptible-Infectious-Recovered) model (PRD 2.1)."""

from __future__ import annotations

import logging

import numpy as np

from models.base import Model, check_non_negative, check_positive

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "N": 10000.0,
    "beta": 0.05,
    "gamma": 0.1,
    "S0": 9999.0,
    "I0": 1.0,
    "R0": 0.0,  # initial recovered count
    "days": 100,
    "dt": 1.0,
}


class SIRModel(Model):
    """SIR model with basic reproduction number R0 = beta / gamma.

    Config key ``R0`` is the initial number of recovered individuals; the basic
    reproduction number is exposed as ``basic_reproduction_number``.
    """

    def __init__(self, config=None) -> None:
        user_config = dict(config or {})
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(user_config)
        super().__init__("SIR", cfg["days"], cfg["dt"])
        self.N = check_positive("N", cfg["N"])
        self.beta = check_non_negative("beta", cfg["beta"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.S0 = check_non_negative("S0", cfg["S0"])
        self.I0 = check_non_negative("I0", cfg["I0"])
        self.initial_recovered = check_non_negative("R0", cfg["R0"])
        total = self.S0 + self.I0 + self.initial_recovered
        if abs(total - self.N) > 1e-6 * self.N:
            raise ValueError(f"S0 + I0 + R0 must equal N ({self.N}), got {total}")
        self.basic_reproduction_number = self.beta / self.gamma

    def _rhs(self, state: np.ndarray) -> np.ndarray:
        """Right-hand side of the SIR equations."""
        s, i, _ = state
        new_infections = self.beta * s * i / self.N
        recoveries = self.gamma * i
        return np.array([-new_infections, new_infections - recoveries, recoveries])

    def run_simulation(self) -> dict:
        """Simulate the model.

        Returns:
            dict with keys "S", "I", "R": arrays with one value per day (day 0..days).
        """
        logger.info("Running SIR model (R0=%.3f)", self.basic_reproduction_number)
        history = self.integrate(
            self._rhs, [self.S0, self.I0, self.initial_recovered]
        )
        return {
            "S": history[:, 0].copy(),
            "I": history[:, 1].copy(),
            "R": history[:, 2].copy(),
        }
