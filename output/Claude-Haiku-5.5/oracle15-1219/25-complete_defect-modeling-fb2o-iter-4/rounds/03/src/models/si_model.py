"""Susceptible-Infectious (SI) model.

Equations (frequency-dependent contact form):
    dS/dt = -beta * r * S * I / N
    dI/dt = +beta * r * S * I / N
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np

from models.base_model import EpidemicModel


class SIModel(EpidemicModel):
    """SI epidemic model with a configurable contact rate."""

    DEFAULTS: Dict[str, Any] = {
        "N": 10000,
        "beta": 0.01,
        "r": 10.0,
        "S0": 9999,
        "I0": 1,
        "days": 200,
        "dt": 1.0,
    }

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        cfg = dict(self.DEFAULTS)
        cfg.update(config or {})
        super().__init__("SI", cfg["N"], cfg["days"], cfg["dt"])
        self.beta = self.check_rate("beta", cfg["beta"])
        self.contact_rate = self.check_rate("r", cfg["r"])
        self.initial_susceptible = self.to_float("S0", cfg["S0"])
        self.initial_infectious = self.to_float("I0", cfg["I0"])
        self.check_initial_conditions(
            {"S0": self.initial_susceptible, "I0": self.initial_infectious},
            self.population_size,
        )

    def _derivatives(self, y: np.ndarray) -> np.ndarray:
        """Right-hand side of the SI system."""
        s, i = y
        new_infections = self.beta * self.contact_rate * s * i / self.population_size
        return np.array([-new_infections, new_infections])

    def run_simulation(self) -> Dict[str, np.ndarray]:
        """Simulate the model.

        Returns:
            Dictionary with keys ``"S"`` and ``"I"``, each an array with one
            value per day from day 0 to day ``simulation_days``.
        """
        y0 = np.array([self.initial_susceptible, self.initial_infectious])
        trajectory = self.rk4_integrate(self._derivatives, y0)
        return {"S": trajectory[:, 0].copy(), "I": trajectory[:, 1].copy()}
